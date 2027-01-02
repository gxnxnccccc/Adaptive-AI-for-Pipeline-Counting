# Company package

The whole app (web, API and the real model) in one Docker image, saved to one `.tar` file. The company needs only Docker and that file.

## A. Build it (our side)
From the repository root, with Docker running:

1. Put `best.pt` and `best.json` in `models/` ([how to install a model](../ml/README.md#put-a-model-in-the-slot)).
2. Build the app image, add the model, save it to a file:
```
docker build --build-arg YOLO=1 -t spds-yolo .
docker build -f Dockerfile.bundle -t spds:yolo26s .
docker save spds:yolo26s -o spds-yolo26s.tar
```
Always run all three, in order. The second command packages whatever local image is tagged `spds-yolo`, so skipping the first one ships an old app.

Rebuild the package after every web change. Packages built before 2027-01-02 undercount very big loads ([problem log](problem-log.md), 2027-01-02).

Name the tag and the file after the model you put in. `yolo26s` is the example here; the model's name is in `best.json`.

Hand over the `.tar` directly. Do not commit it, and do not push the image to a registry: the model is inside.

## B. Run it (the company)
```
docker load -i spds-yolo26s.tar
docker run -d --name spds -p 127.0.0.1:8000:8000 --restart unless-stopped spds:yolo26s
```
Open http://localhost:8000. To check it, open http://localhost:8000/health: `status` must be `ok` and the model must be listed as `up`. Give it a few seconds to start.

## Know before you use it
- **Computer:** x86-64 only, as built. The image is about 1.4 GB.
- **Data:** kept in memory and lost when the container stops. To keep it, either pass `SUPABASE_URL` and `SUPABASE_SECRET_KEY` at run time (`--env-file <file>`; never build them in), or have the company's backend call the API and store the results ([API guide](api-guide.md)).
  - The Supabase project must already be set up: the migrations in `api/supabase/migrations/` applied and the photo bucket in place.
  - Write the values in the env file **without quotes**. Quoted or malformed values silently fall back to memory while `/health` still says `ok`, so check that `/health` shows `"storage":"supabase"`. That checks the format of the values, not the connection.
- **Access:** there is no login. Use it on your own machine or an internal network only, never on the internet ([security review](../api/docs/security-review.md)). The command above opens it to this machine only.
- **Licence:** the image contains the model and Ultralytics, which is AGPL-3.0. Check the licence before a company rollout.
