# The Watcher

The [profile illustration](../assets/guardian/observatory.svg) is a **repository snapshot**, not an account-wide contribution count. Reproduce it from a full clone with Git and Python 3.11+ in the repository root:

```sh
python -B tools/observatory.py --revision 47fd597 --output assets/guardian/observatory.svg
```

Use `--revision HEAD` to refresh it locally. Git mode counts all reachable commits, including merges, by committer date (`%cs`). The snapshot date is the selected commit’s date.

## Reading the constellation

Stars follow active dates from left to right, skipping inactive days. Height shows the count; gold marks the highest point. Longer histories combine consecutive active dates into groups of `ceil(active days / 12)` to keep at most twelve stars. The three numbers always use individual days. Ties for the daily peak show the earliest date.

## Optional profile calendar

For a personal repository, manually run **Actions → Render the Watcher → Run workflow** and download the **watcher** artifact. It contains only `watcher.svg`, using the repository owner’s contributions visible to the workflow token over the last 365 complete UTC days. It does not publish or change the README. A profile calendar counts GitHub contributions, not just commits.

To render an existing GraphQL response offline, supply the exact first and last dates requested, including any inactive days:

```sh
python -B tools/observatory.py --calendar calendar.json --start 2025-12-11 --end 2026-12-10 --output watcher.svg
```

Use the [workflow’s query](../.github/workflows/observatory.yml). The renderer reads `data.user.contributionsCollection.contributionCalendar.weeks[].contributionDays[]` with `date` and `contributionCount`. It rejects errors, gaps, stale dates, invalid counts and mismatched totals before replacing the output. The local renderer never requests account data.

Run the offline tests with `python -B -m unittest discover -s tools -p test_observatory.py -v`.
