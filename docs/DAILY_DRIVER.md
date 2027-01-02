# TraceVouch daily trial

Use synthetic recordings for the trial. Never paste a real credential into a trace.

1. **Check a clean workspace.** From the repository root, activate the virtual environment. Stop existing local servers on ports 8000 and 5173 before running `bash scripts/local_smoke_test.sh` or `./scripts/local_smoke_test.ps1`. Look for exit code 0 and “Local smoke passed”. The check closes its own servers and discards its temporary databases.
2. **Start your persistent workspace.** Run `make up` with Docker Compose or follow the [Windows quickstart](USER_GUIDE.md#windows-quickstart) in two terminals. Open [the home page](http://localhost:5173/). Choose **Create local account** to sign up once, then use **Log in**. Check that the theme survives a refresh.
3. **Inspect a failed run.** Choose **Email · Sent instead of drafted** and click **Run demo**. Open **Timeline** and find the send action. Compare it with **Email · Saved draft**. Back on the dashboard, open **View** on the failed run. Expand **Create assertion**, select **Action is forbidden**, enter `send_email` and click **Run checks**. Expect a failure.
4. **Test both import formats.** Open **Import trace**, choose **Use sample JSON** and validate. Confirm the dashboard count stays unchanged until you save. Choose **Import another trace** and validate and save the same sample again and choose **Import as new trace**. Verify both runs survive a reload. Try the CSV below, then remove the last field on one row to test validation.
5. **Record any regressions.** Optionally compare Lighthouse LCP and CLS against [the checklist](../CHECKLIST.md). Record the date, browser, viewport, expected result and actual result without personal data.
6. **Log out and back up.** Verify [the dashboard](http://localhost:5173/dashboard) redirects to login. Stop the servers. For native installs copy all `data/tracevouch*.db` files together to a new dated private directory outside Git. For Compose, preserve and back up the named data volume. Avoid volume removal. Verify the backup with SQLite's `PRAGMA integrity_check` on each copy. Expect `ok`.

## CSV example

```csv
step_id,agent_name,action,observation,expected_verdict
,Publisher,load_page,loaded,pass
,Publisher,publish_page,published,fail
```
