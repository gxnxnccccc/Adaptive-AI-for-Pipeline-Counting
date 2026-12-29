# Live smoke test for the team API: upload -> stored photo urls -> confirm (with corrections) -> history -> stats.
# Run from api\:  powershell -ExecutionPolicy Bypass -File scripts\smoke.ps1 [-Dir <photo folder>] [-Count 3]
# Sends the first -Count .jpg/.jpeg/.png/.webp files of -Dir (default samples\) untouched (no client compression),
# plus one generated non-image file. Prints counts, sizes and the batch_id only, never file names or paths.
# The server must already be running (python -m uvicorn app.main:app --port 8000).
# Reads no secrets and prints no headers: it only talks to the API over HTTP.
# With storage = supabase it WRITES REAL ROWS (one batch). Cleanup: see scripts\smoke_check.sql.
param(
    [string]$Base  = "http://127.0.0.1:8000",
    [string]$Dir   = (Join-Path $PSScriptRoot "..\..\samples"),   # samples\ at the repo root
    [int]$Count    = 3
)

$ErrorActionPreference = "Stop"
$script:fails = 0
$utf8 = New-Object System.Text.UTF8Encoding $false   # no BOM

function Check($ok, $name) {
    if ($ok) { Write-Host "[PASS] $name" -ForegroundColor Green }
    else     { Write-Host "[FAIL] $name" -ForegroundColor Red; $script:fails++ }
}

# Run curl.exe, return @{ Status = <http code>; Body = <text> }. Never prints headers.
function Invoke-Api([string[]]$curlArgs) {
    $out = [System.IO.Path]::GetTempFileName()
    try {
        $code = & curl.exe -s -o $out -w "%{http_code}" @curlArgs
        $body = [System.IO.File]::ReadAllText($out, $utf8)
    } finally { Remove-Item $out -ErrorAction SilentlyContinue }
    return @{ Status = [int]$code; Body = $body }
}

function Post-Json([string]$url, $obj) {
    $tmp = [System.IO.Path]::GetTempFileName()
    try {
        [System.IO.File]::WriteAllText($tmp, ($obj | ConvertTo-Json -Depth 5 -Compress), $utf8)
        return Invoke-Api @("-X", "POST", "-H", "Content-Type: application/json", "--data-binary", "@$tmp", $url)
    } finally { Remove-Item $tmp -ErrorAction SilentlyContinue }
}

function Stop-Smoke {
    Write-Host ""
    Write-Host "$($script:fails) CHECK(S) FAILED" -ForegroundColor Red
    exit 1
}

# 1. health
Write-Host "== 1. GET /health"
$r = Invoke-Api @("$Base/health")
Check ($r.Status -eq 200) "health status 200 (got $($r.Status))"
if ($r.Status -ne 200) { Write-Host "Server not reachable at $Base. Start it first."; Stop-Smoke }
$health = $r.Body | ConvertFrom-Json
Write-Host "  storage = $($health.storage)"
Check ($health.storage -in @("supabase", "memory")) "storage is supabase or memory (got $($health.storage))"
if ($health.storage -eq "supabase") { Write-Host "  NOTE: writes real rows to Supabase." -ForegroundColor Yellow }

# 2. pick files (+ one non-image file to test per-image errors)
# Privacy: prints only counts and sizes, never file names or folder paths.
Write-Host "== 2. Pick $Count images from the photo folder (-Dir)"
if (-not (Test-Path $Dir)) { Write-Host "Photo folder not found (check -Dir)."; Stop-Smoke }
$files = @(Get-ChildItem $Dir -File |
    Where-Object { $_.Extension -match '^\.(jpg|jpeg|png|webp)$' } |
    Sort-Object Name | Select-Object -First $Count)
if ($files.Count -lt $Count) { Write-Host "Need $Count images in the photo folder, found $($files.Count)."; Stop-Smoke }
for ($i = 0; $i -lt $files.Count; $i++) { Write-Host "  image $($i + 1): $($files[$i].Length) bytes" }
$fake = Join-Path ([System.IO.Path]::GetTempPath()) "smoke_not_an_image.jpg"
[System.IO.File]::WriteAllText($fake, "this is not an image", $utf8)

# 3. upload: real images + the fake one, in ONE batch (team design: per-image errors, request still 200)
Write-Host "== 3. POST /api/counts ($Count images + 1 non-image file)"
$up = @()
foreach ($f in $files) { $up += @("-F", "images=@$($f.FullName)") }
$up += @("-F", "images=@$fake", "-F", "operator_id=smoke", "$Base/api/counts")
try { $r = Invoke-Api $up } finally { Remove-Item $fake -ErrorAction SilentlyContinue }
Check ($r.Status -eq 200) "upload status 200 (got $($r.Status))"
if ($r.Status -ne 200) { Write-Host $r.Body; Stop-Smoke }
$json = $r.Body | ConvertFrom-Json
$batchId = $json.batch_id
$imgs = @($json.images)
Check ([bool]$batchId) "batch_id present"
Check ($imgs.Count -eq ($Count + 1)) "$($Count + 1) image results (got $($imgs.Count))"

$total = 0
$table = @()
for ($i = 0; $i -lt $imgs.Count; $i++) {
    $img = $imgs[$i]
    $keys = @($img.PSObject.Properties.Name)
    foreach ($k in @("image_id", "filename", "count", "pipes", "original_bytes", "error")) {
        if ($keys -notcontains $k) { Check $false "image $($i + 1): key '$k' present" }
    }
    if ($i -lt $Count) {
        Check (-not $img.error -and $img.count -eq @($img.pipes).Count) "image $($i + 1): no error, count == pipes length"
        Check ([long]$img.original_bytes -eq $files[$i].Length) "image $($i + 1): original_bytes = bytes sent ($($files[$i].Length), got $($img.original_bytes))"
        $total += [int]$img.count
    } else {
        Check ([bool]$img.error -and -not $img.count) "non-image file: has error, no count"
    }
    $table += [pscustomobject]@{ image_id = $img.image_id; original_bytes = $img.original_bytes; count = $img.count; error = $img.error }
}
$table | Format-Table -AutoSize | Out-String | Write-Host
Write-Host "  model total = $total"

# 3b. stored photos: good images have a url, the non-image has none; one url really downloads
Write-Host "== 3b. GET /api/counts/{batch_id}/images"
$r = Invoke-Api @("$Base/api/counts/$batchId/images")
Check ($r.Status -eq 200) "images status 200 (got $($r.Status))"
if ($r.Status -eq 200) {
    $items = @(($r.Body | ConvertFrom-Json).items)
    Check ($items.Count -eq ($Count + 1)) "$($Count + 1) image urls (got $($items.Count))"
    for ($i = 0; $i -lt $items.Count; $i++) {
        $it = $items[$i]
        Check ($it.image_id -eq "img_$($i + 1)" -and [int]$it.expires_in -gt 0) "image $($i + 1): id img_$($i + 1), expires_in > 0"
        if ($i -lt $Count) { Check ([bool]$it.url) "image $($i + 1): url present (stored)" }
        else               { Check ($null -eq $it.url) "non-image file: url = null (not stored)" }
    }
    $first = $items[0].url
    if ($health.storage -eq "supabase" -and $first) {
        # the signed URL holds a short-lived token: fetch it, never print it
        $g = Invoke-Api @($first)
        Check ($g.Status -eq 200) "signed url download 200 (got $($g.Status))"
    } elseif ($first) {
        Check ($first.StartsWith("data:image/")) "memory mode: data:image/ url"
    }
} else { Write-Host $r.Body }

# 4. confirm with the model total + corrections (1 pipe removed, 1 box added) on the first good image with a pipe.
#    Contract: corrections change neither actual_amount nor model_total, so the checks below still hold.
$doNumber = "SMOKE-" + (Get-Date -Format "yyyyMMddHHmmss")
$corr = $null
for ($i = 0; $i -lt $Count; $i++) {
    if ([int]$imgs[$i].count -ge 1) {
        # @(0) and @(,@(...)) stay arrays inside the hashtable: JSON "removed":[0], "added":[[10,10,20,20]]
        $corr = @{ image_id = $imgs[$i].image_id; removed = @(0); added = @(, @(10, 10, 20, 20)) }
        break
    }
}
if (-not $corr) {
    Write-Host "  NOTE: no good image with count >= 1, sending only an added box on img_1." -ForegroundColor Yellow
    $corr = @{ image_id = "img_1"; removed = @(); added = @(, @(10, 10, 20, 20)) }
}
Write-Host "  corrections on $($corr.image_id): removed $(@($corr.removed).Count), added 1"
$body = @{ do_number = $doNumber; actual_amount = $total; notes = "smoke test"; corrections = @($corr) }
Write-Host "== 4. POST /api/counts/{batch_id}/confirm  (do_number $doNumber)"
$r = Post-Json "$Base/api/counts/$batchId/confirm" $body
Check ($r.Status -eq 200) "confirm status 200 (got $($r.Status))"
if ($r.Status -eq 200) {
    $rec = $r.Body | ConvertFrom-Json
    Check ($rec.status -eq "confirmed") "status = confirmed (got $($rec.status))"
    Check ($rec.model_total -eq $total -and $rec.actual_amount -eq $total) "model_total = actual_amount = $total"
    Check ($rec.flagged -eq $false) "flagged = false"
} else { Write-Host $r.Body }

# 5. second confirm must be rejected
Write-Host "== 5. Confirm again"
$r = Post-Json "$Base/api/counts/$batchId/confirm" $body
Check ($r.Status -eq 409) "second confirm -> 409 (got $($r.Status))"

# 6. history search finds it
Write-Host "== 6. GET /api/counts?q=$doNumber"
$r = Invoke-Api @("$Base/api/counts?q=$doNumber")
Check ($r.Status -eq 200) "history status 200 (got $($r.Status))"
if ($r.Status -eq 200) {
    $hit = @(($r.Body | ConvertFrom-Json).items | Where-Object { $_.batch_id -eq $batchId })
    Check ($hit.Count -eq 1 -and $hit[0].status -eq "confirmed") "batch listed as confirmed"
    if ($hit.Count -eq 1) {
        $h = $hit[0]
        Check ($h.model_total -eq $total -and $h.actual_amount -eq $total) "history model_total = actual_amount = $total (got $($h.model_total) / $($h.actual_amount))"
        Check ($h.variance -eq 0) "history variance = 0 (got $($h.variance))"
        Check ($h.flagged -eq $false) "history flagged = false (got $($h.flagged))"
        Check ([bool]$h.confirmed_at) "history confirmed_at set"
    }
}

# 7. stats respond
Write-Host "== 7. GET /api/stats"
$r = Invoke-Api @("$Base/api/stats")
Check ($r.Status -eq 200) "stats status 200 (got $($r.Status))"
if ($r.Status -eq 200) {
    $s = $r.Body | ConvertFrom-Json
    Check ($s.confirmed_total -ge 1) "confirmed_total >= 1 (got $($s.confirmed_total))"
    Write-Host "  detections_today=$($s.detections_today) confirmed_total=$($s.confirmed_total) correction_rate=$($s.correction_rate) failed_images_today=$($s.failed_images_today)"
}

# summary
Write-Host ""
Write-Host "batch_id:  $batchId"
Write-Host "do_number: $doNumber"
if ($health.storage -eq "supabase") {
    Write-Host "Check rows: run scripts\smoke_check.sql in the Supabase SQL editor (replace BATCH_ID_HERE)."
    Write-Host "Clean up:   the commented delete at the bottom of that file."
    Write-Host "Photos:     Storage -> pipe-images/batches/$batchId/ (not removed by the delete; delete by hand)."
}
if ($script:fails -gt 0) { Stop-Smoke }
Write-Host "ALL CHECKS PASSED" -ForegroundColor Green
