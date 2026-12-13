# Future improvements

> [!IMPORTANT]
> **Nothing here is built yet.** This is the list of what to improve next, why, and in what order.
> Checked on 2026-12-13 against tag `api-2026-12-13`. What already works is in the [API guide](api-guide.md) and the [handoff](../api/docs/handoff.md).

## The short version
1. **Fix the labels first.** Until then we can't tell which model is better.
2. **Two problems can mislead an operator today:** the app doesn't say when it runs on the fake detector (A1), and a wrong count often shows no warning (A2).
3. **The trained models exist on one PC only** (B1). A disk failure loses them.
4. **No login yet** (D1). Keep the app off the internet until there is one.

## Waiting for a person

| # | What | Who |
|---|---|---|
| 1 | [Open the pull request](https://github.com/gxnxnccccc/Adaptive-AI-for-Pipeline-Counting/compare/main...API) from `API` into `main`. All checks passed on 2026-12-13. Tell everyone that `Tang/...` becomes `api/`, `web/`, `demo/`, `docs/` and `ml/`, so they update their branches after the merge | API owner |
| 2 | Require the `passed` check on `main` ([how](ci-cd.md#one-time-setup-repository-owner)) | Repository owner |
| 3 | Fix the labels in Roboflow, starting with the 54 photos that miss 50 or more. List: `datasets/label-check/suspicious.csv` (on the ML PC, not in git) | ML team |
| 4 | Copy the model files somewhere safe (B1) | ML team |
| 5 | Take 10 or more normal phone photos and count the pipes by hand (B3) | ML team |
| 6 | Send the GitHub names of the web and demo owners, for review requests | Full-stack team |
| 7 | Ask the company about the model licence (AGPL-3.0) and the server | Project lead |
| 8 | Answer: can one delivery have several photos of the **same** stack? (C3) | Full-stack team, company |

## A. Operators can be misled

| # | Problem today | Improvement | Team | Size |
|---|---|---|---|---|
| **A1** | The app shows "online" even when the **mock detector** runs or a model is down. It only checks that `/health` answers, and `/health` always answers `200`. The published Docker image uses the mock, so its counts are not real | Read `status` and `detector` from `/health`. Show "Demo mode: counts are not real" or "Model down" | Full-stack | Small |
| **A2** | Boxes below 0.5 confidence are highlighted, but the model already hides everything below 0.45. Only 2.4% of boxes are ever highlighted, and **16 of the 59 badly counted photos have none** | The API marks a photo "needs review" and says why. Set the limits on the fixed labels | API + ML, then full-stack | Medium |
| **A3** | The pipe type is sent by the API but not shown in the app | Show `label` on the box or in the photo summary | Full-stack | Small |

"Badly counted" means off by more than 5%. Measured with YOLO26s on 194 validation photos.

## B. Counting better

| # | Problem today | Improvement | Team | Size |
|---|---|---|---|---|
| **B1** | Model weights and label lists are on one PC and not in git | Keep a copy in private storage, with the name and score of each model | ML | Small |
| **B2** | 268 of 989 photos have suspicious labels, about 14,500 pipes probably unlabelled. 14 photos stop at exactly 300 labels, which looks like an auto-labelling limit | Fix, export again, re-score both models with `ml/promote.py` | ML | Large |
| **B3** | All training photos are stretched to 1280x1280. Normal phone photos were never tested with counts | Count the photos from step 5 above. If the results are worse, export with "Fit within" and retrain | ML | Medium |
| **B4** | **A few photos decide which model wins.** Half of the photos are off by 2 pipes or less, but the worst 10 hold 65% of all the error. Leaving out one mislabelled photo changes the winner | Let the entry test also compare the share of photos within 5%, and print the worst photos | ML | Small |
| **B5** | Some test photos show the same delivery or were taken in the same minute as a training photo: 10 of 133 in test, 14 of 194 in validation (judged by file name). Scores can look slightly too good | Keep photos of one delivery in the same split (`ml/prep.py`) | ML | Small |
| **B6** | Operators' corrections are saved, but nothing turns them into training data | A script that exports confirmed photos and corrected boxes in YOLO format | API + ML | Medium |
| **B7** | The Roboflow model was never measured on our test photos | Run `ml/roboflow_baseline.py` once there is a key | ML | Small |

### The black box with three models (decided 2026-12-13)
```
            ┌─> model 1 ─┐
photo ──────┼─> model 2 ─┼─> keep a pipe if 2 of 3 found it ─> one count ─> operator confirms
            └─> model 3 ─┘
```
- **Why not the average of the counts?** It would not match the boxes on the screen, and one bad model pulls it away. On a photo with 332 pipes, 159 and 306 average to 232.
- **When a fourth model arrives,** the weakest in the entry test leaves, not the oldest.
- **The app does not change:** still one count and one list of boxes.
- **Start when** the labels are fixed and a third model exists. Choose models that make different mistakes: our two miss mostly the same pipes, and averaging them barely helped.
- **Cost:** about three times the detection time. One model takes about 1.2 s for 3 photos on a CPU.
- **Not tested yet:** voting with three models.

## C. API and data

| # | Problem today | Improvement | Team | Size |
|---|---|---|---|---|
| **C1** | If the model crashes on one photo, the **whole upload is lost** (`500`, nothing saved). Tested: 1 failure in 5 photos | Return the error on that photo and keep the others, as for unreadable files | API | Small |
| **C2** | We don't save which model counted a photo, or the type of each pipe | Apply the [planned migration](api-contract.md#planned-migration-model-counts-and-pipe-type-not-applied) to Supabase, **then** merge the code | API | Medium |
| **C3** | The batch total adds up every photo. Two photos of the same stack are counted twice, with no warning | Decide the rule first, then show it on the upload screen | Full-stack + API | Small |
| **C4** | The daily chart loads every batch of the period. Supabase returns at most 1,000 rows by default, so a busy month may show too little. Not checked on our project | Let the database count per day | API | Small |
| **C5** | Operators can remove at most 1,000 boxes per photo, but the model can return 2,000 | Raise the limit to match | API | Small |
| **C6** | Drafts and photos are kept forever | Agree how long to keep them, then delete automatically | API + company | Medium |
| **C7** | This version with the real model has not run against Supabase | Run `api/scripts/smoke.ps1` with the keys before the first real use | API | Small |

## D. Security and release

| # | Problem today | Improvement | Team | Size |
|---|---|---|---|---|
| **D1** | **No login.** Anyone who can reach the API can read and confirm everything | Supabase login checked by the API. Until then: private network only | API + full-stack | Large |
| **D2** | Stored photos can keep their GPS position | Always remove it before storing | API | Small |
| **D3** | No limit on how often someone can call the API | Set it on the server in front of the app | Whoever sets up the server | Small |
| **D4** | The YOLO image installs whichever `torch` version is newest, so a rebuild can behave differently | Pin the version | API | Small |
| **D5** | No automatic test opens the app in a browser with the API behind it | One test: upload, correct, confirm, see it in the history | Full-stack | Medium |
| **D6** | There is no deployment to a company server | Needs the answers from step 7 above | API | Medium |

More detail on D1 to D3: [security review](../api/docs/security-review.md).

## Suggested order

| When | What | Why |
|---|---|---|
| **1. Now** | Merge, B1, A1, C1 | Small, and they prevent lost work or false trust |
| **2. While labels are being fixed** | B4, B5, C2, D2, D4, A3 | None of them depends on the labels |
| **3. After the labels are fixed** | Re-score the models, B3, A2, B6 | The limits and scores mean something only then |
| **4. Before customers use it** | D1, D3, C6, C7, licence answer | Required for real data |
| **5. Later** | Three-model black box, D5, D6 | Needs a third model and a server |

Sizes are estimates: small = up to a day, medium = a few days, large = a week or more.

## Where the numbers come from
- Model numbers: 194 validation photos, YOLO26s at confidence 0.45. They use the **current, partly wrong labels**, so they will change after B2.
- C1 was tested by making the detector fail on purpose. A1, A3, B6, C3, C5 and D4 were found by reading the code.
- Not checked: the app in a browser with the real model, the live Supabase project, and many users at once.
