# Deploy to Render

The shop runs at https://coffee-machine-pos.onrender.com.

## A new deployment

1. In the [Render dashboard](https://dashboard.render.com), choose New, then Blueprint, and pick this repository. `render.yaml` creates the web service and the Postgres database.
2. **Use paid plans for real sales.** Change both `plan` values in `render.yaml` and push. A plan changed only in the dashboard can be set back by the next push. A free database expires 30 days after it is created and is deleted 14 days later, and a free site sleeps after 15 quiet minutes ([Render's limits](https://render.com/docs/free)).
3. Open the service's URL. Copy `SETUP_CODE` from the service's Environment page into the setup form and create your manager account.

Every push to the connected branch deploys again. The container runs `flask prepare-db` first, so database changes are applied before the new version starts.

## Upgrading a deployment from before orders existed

Back up the database first. The upgrade runs by itself, keeps every old sale and leaves the old table in place. If the `admin` account still has the old default password, it must be changed at the next sign-in.

## If it does not start

Read the service log. A failed upgrade is rolled back and the old data is untouched. `/healthz` answers `ok` when the app can reach its database.
