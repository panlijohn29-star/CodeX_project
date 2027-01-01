# Report Platform

A Flask-based internal report platform for running accounting and operations reports from one shared web dashboard.

## Features

- `Closing Report`: generate office closing reports as Excel files and download them as a zip package.
- `AR/AP breakdown`: search AR, AP, or combined AR/AP charge details with filters for ETD, job type, customer, and billing office. Results support query preview, sortable columns, and CSV download.
- `Offset Invoice`: generate AR/AP offset invoice upload workbooks from invoice numbers.
- `Archive Currency Invoice`: verify two currency invoices and archive them after confirmation.
- `Related Office Modification`: create related office data for a two-job HAWB after confirmation.
- `SQL Query`: approved users can run SQL, terminate active queries, export result sets to Excel, and save private `.sql` scripts.
- `Eason_DFW_Billing`: process a DFW billing workbook and generate full, DO, and NODO upload files.
- `Eason Client Report`: search AP/AR charges by JOB_NO or HBL_NO for a billing office, with CSV export.
- `ORD AE Closing Report`: review ORD air-export closing status and GP, then export results or a batch-closing file.
- `ORD_DO_ALLOCATION_V2`: allocate carrier PRO costs across ORD DO/IWT HBL rows (remark-assigned amounts, then chargeable weight; IWT weights from WMS + XC; IWT handling office from XC) and generate AP/AR upload workbooks.
- `ORD_Inv_lookup`: upload a Raw Excel file (PRO#, AMT, DO#), look up customers in XC and AP invoices in SC (SELECT only), and export Raw_INV / Look_UP / Validation_Report with per-PRO USD reconciliation. Requires XC and SCDBUS.
- `HTS Code Update` (SCDBUS): Step 1 takes either the two Census fixed-width files `exp-code.txt` + `imp-code.txt` (merged in the page: all EXP rows plus IMP rows whose code is not in EXP, sorted by code; columns code, long description, unit 1, unit 2; this replaces the old `build_hts.py`) or an Excel file (first sheet, columns FREE_FIELD1 = 10-digit HTS code, FREE_FIELD2-4 = description/units, or the headers hs/lalpha/auq1/AUQ2; other columns such as IMP_EXP are ignored), previews it, then TRUNCATEs the temp table `s_sys_dict_outside_code_hts202501` and loads the file with REMARK = today's date (a file with invalid rows is rejected; TRUNCATE cannot be rolled back). Step 2 publishes the temp table to `s_sys_dict_outside_code` (SYS_CODE_TYPE_ID = 2016110115490001) in one transaction: the active batch (rows whose B_OCEAN/AIR fields are not NULL) is expired by setting those four fields to NULL (its REMARK is kept), and the temp-table rows are inserted as a new active batch with REMARK from the temp table, B_* = 1 and SYS_CODE_ID = yyMMdd + 9-digit sequence. The preview lists new, removed and changed codes; publishing is refused if the batch REMARK already exists, the temp table is empty or has mixed REMARKs, or there is not exactly one active batch. A batch list can make any earlier batch the only active one again. It is a Tools feature, so an administrator must grant it to a role.
- `Update XC/AE/WMS password`: look up a username in `apex-system.sys_user` (the shared login table for XC, AE, and WMS) and reset its password to `Apex@123.com!` (`password = 'c87cfd124219bce80cfc37d9c4d0cab3'`, `salt = 'apex'`, updates `password_modify_time` / `password_modify_by`, unlocks the account, updates `last_login_time`, and clears `need_reset_email`). Uses the existing `XC_DB_*` connection and requires `SELECT, UPDATE` on `apex-system.sys_user`. It is a Tools feature, so an administrator must grant it to a role.
- `Truck Rate Manager`: manage pickups (name and address are editable), the delivery areas and ZIPs each pickup serves, and per-pickup rates, with a rate matrix, multi-pickup quote check, ZIP Map, and administrator operation log.

- `PDF Field Extraction`: upload invoices, bills, and waybills (PDF, images, email, spreadsheets), extract fields with AI using per-vendor templates, review the results, and export to Excel or CSV. It is the former standalone PDF_EXTRACT app, served at `/tools/pdf-extract/` behind the platform login and feature grants; see `pdf_extract/` for its code. It is a Tools feature, so an administrator must grant it to a role.

## Requirements

- Python 3.10+
- MySQL access for the configured database profiles

Python dependencies are listed in `requirements.txt`.

## Setup

```powershell
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Update `.env` with the database connection values:

```text
DB_HOST=your-mysql-host
DB_PORT=3306
DB_USER=your-user
DB_PASSWORD=your-password
SCDBUS_DATABASE=scdbus
SCDBCA_DATABASE=scdbca
```

You can also override each database profile separately with `SCDBUS_HOST`, `SCDBUS_USER`, `SCDBUS_PASSWORD`, `SCDBUS_PORT`, `SCDBCA_HOST`, `SCDBCA_USER`, `SCDBCA_PASSWORD`, and `SCDBCA_PORT`.

Set `FLASK_SECRET_KEY` to a private random value before startup; replace the example `change-me` value. Existing environment variables take precedence over `.env`. Restart the app after configuration changes. Database timeout settings are `DB_CONNECT_TIMEOUT` (10 seconds), `DB_READ_TIMEOUT` (600), and `DB_WRITE_TIMEOUT` (600). `CLOSING_REPORT_MAX_WORKERS` defaults to 4.

`ORD_DO_ALLOCATION_V2` also requires dedicated XC and WMS connections, in addition to `SCDBUS`. Set `XC_DB_SSL=true` / `WMS_DB_SSL=true` if the server requires TLS:

```text
XC_DB_HOST=your-xc-mysql-host
XC_DB_PORT=3306
XC_DB_USER=your-xc-user
XC_DB_PASSWORD=your-xc-password
XC_DB_NAME=your-xc-database

WMS_DB_HOST=your-wms-mysql-host
WMS_DB_PORT=3306
WMS_DB_USER=your-wms-user
WMS_DB_PASSWORD=your-wms-password
WMS_DB_NAME=your-wms-database
```

### Truck Rate storage and ZIP Map

Shared business data defaults to `instance/truck_rate_data.json`. For deployment, set `TRUCK_RATE_DATA_PATH` to an absolute path outside the application folder, for example `C:\CodeX-data\truck_rate_data.json`, and include it in backups. The application must be able to write to that directory. Concurrent saves use revision checks to prevent stale pages from overwriting newer changes. Successful business edits record the signed-in user, UTC time, and old/new values. The Operation Log is available to the built-in admin and accounts assigned the `admin` role.

Rates belong to a pickup. Each pickup uses a zone set (its delivery areas and ZIPs); by default a pickup has its own, and pickups can share one when their areas are identical but their prices differ. Inside a zone set a State + ZIP belongs to one area and area names are unique. The first start after this upgrade converts single-pickup data automatically: a **Bensenville** pickup (1301 Devon Ave., Bensenville, IL 60106) is created, existing areas move into its zone set, and their rates become its rates. The previous file is kept beside the data as `truck_rate_data.pre-origins.json`. Pickup names and addresses can be edited in the app; changing an address re-locates it on the map but never changes rates.

Rates have validity periods. Each price for a pickup and area has an optional **Effective from** and **Effective to** date (inclusive, America/Chicago calendar days, blank = no limit), and periods for the same pickup and area cannot overlap. Existing prices become open-ended periods on first start (the previous file is kept as `truck_rate_data.pre-periods.json`). A period is *Expiring soon* during its last 30 days and *Expired* after its end date. To keep using an expired price, use **Renew**: it copies the old prices into a new period (starting today by default; the gap stays unpriced unless you start on the day after the old one ended) and leaves the old period as history. **Extend** only moves the end date of a period that has not ended. Adding a period that starts inside a running one asks to end the running one the day before. Ended periods are locked: only administrators (the same accounts that see the Operation Log) can edit or delete them, and the server enforces this. The Rate matrix can show the prices valid on any date and renew many areas at once, optionally changing prices by a percentage. Quotes take a ship date and use the price valid that day.

**Export All Data** and the daily backup use one row per pickup, area, validity period, and ZIP (`pickup, zone_set, area_name, group, ftl_rate, per_kilo_rate, effective_from, effective_to, city, state, zip`); **Export current rates** only includes the prices valid today. **Import CSV** reads columns by name and accepts the area template (`pickup, area_name, group, city, state, zip`), the rate template (`pickup, area_name, ftl_rate, per_kilo_rate, effective_from, effective_to`, dates as `2026-10-01` or `10/1/2026`), an Export All Data file, or the earlier single-pickup format (applied to the selected pickup). Importing a rate whose dates match an existing period updates it; otherwise it adds a period and, if it overlaps a running one, ends that one the day before and lists the change.

The server's `backup_truck_rate.py` creates a CSV with the same columns and rows as **Export All Data**. It reads the shared data file under the same file lock used by the web app. Backups default to a `backups` folder beside `TRUCK_RATE_DATA_PATH`, with names such as `2026-10-08.csv`. It never overwrites an existing date. Set `TRUCK_RATE_BACKUP_DIR` to an absolute folder if needed. The date uses `America/Chicago` by default; `TRUCK_RATE_BACKUP_TZ` can change this. A missing or invalid source file makes the command fail instead of creating an empty backup.

On the Ubuntu server, the user-level systemd files in `deploy/` run the script daily at 02:00 Chicago time, even if the web page is closed. Install them as `panlijohn` after deploying the script:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/truck-rate-backup.service deploy/truck-rate-backup.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now truck-rate-backup.timer
systemctl --user start truck-rate-backup.service  # create and verify today's backup
systemctl --user list-timers truck-rate-backup.timer
```

Check failures with `journalctl --user -u truck-rate-backup.service -n 30`. If the server was off, the next run captures the current data and date; past-day snapshots cannot be reconstructed. The CSV covers business fields only, so keep the JSON data file in server backups too if the Operation Log and map caches must be recoverable.

The ZIP Map uses saved location coordinates for ZIP center points. Optional ZIP boundaries require both `TRUCK_RATE_GOOGLE_MAPS_API_KEY` and `TRUCK_RATE_GOOGLE_MAP_ID`; the Map ID must be a vector Map ID with a published style enabling the **Postal Code** boundary layer. If configuration or boundary coverage is unavailable, ZIP points remain visible and the map explains the limitation. The postal-code place ID cache is system data and does not appear in the Operation Log. Keep real configuration values in `.env`.

### PDF Field Extraction

Set `ANTHROPIC_API_KEY` (Claude) and/or `DEEPSEEK_API_KEY` (and optionally `DEEPSEEK_BASE_URL`) in `.env`, then restart. Its SQLite database and uploaded files are stored in `instance/pdf_extract/` by default; for deployment set `PDF_EXTRACT_DATA_DIR` to an absolute, backed-up path outside the application folder. To bring over data from the old standalone app, copy its `data/` folder contents (`app.db`, `uploads/`) into that directory while the platform is stopped. AI model settings, templates, and output formats are managed inside the tool's own Settings page.

`SQL Query` discovers each valid `*_DATABASE` or `*_DB` profile. Submitted SQL runs with the configured MySQL account's privileges; terminating a query requires MySQL `KILL QUERY` permission. Query results and private scripts are stored in the ignored `reports_v4/` runtime directory. An administrator enables SQL access per account from the dashboard.

## Run

```powershell
python app_v4.py
```

Then open:

```text
http://localhost:5001
```

On Windows, you can also double-click `start_v4_webapp.bat` after setup. It selects `py -3` or `python`, opens `/login`, and starts the app. **The batch file force-stops any process listening on port 5001 before starting.** Use `python app_v4.py` when you need to inspect a port conflict first. The app listens on `0.0.0.0:5001`; close the console or press Ctrl+C to stop it.

## Login

Users are configured in `auth_users_v4.json`; roles and feature grants are configured in `roles_v4.json`. On the first RBAC-enabled start, the platform creates `auth_users_v4.json.pre_rbac_backup.json`, converts legacy plaintext passwords to secure hashes, and leaves every non-admin account with no assigned role.

The built-in administrator ID is `admin`. Use the password configured for your deployment; startup does not create a default account or reset an existing password. If your deployment still uses the original starter password, change it after signing in.

Only `admin` can add, enable/disable, and assign roles to non-admin accounts. Create roles from **Manage roles and feature access**, then grant each role its permitted reports and tools (including SQL Query). An account with no role can sign in but cannot access any feature. Any logged-in user can change their own password.

Set `FLASK_SECRET_KEY` in `.env` before starting the platform. For HTTPS deployment, set `SESSION_COOKIE_SECURE=true`; leave it false only for local HTTP development.

## Restart Notice (scheduled upgrade / restart)

`admin` and accounts with the `admin` role see a **Restart Notice** panel on the dashboard. Pick a restart time (optionally add a note) and click **Publish Countdown**. Every signed-in page, including Truck Rate and PDF Extract, then shows:

| Time before restart | What users see |
| --- | --- |
| 5 minutes | Pop-up asking them to save their work (click "Got it" to dismiss; a small timer stays at the bottom right) |
| 1 minute | A second, red pop-up |
| 30 seconds | Full-screen countdown from 30 to 0 |
| 0 | Maintenance mode: non-admin users get a "System maintenance" page that returns to the platform automatically once service resumes. Admins can still sign in |

During the last 5 minutes new report runs and SQL queries are refused (running ones continue). The process does **not** exit at 0; deploy and restart as usual. Starting the app clears any stored plan, which ends maintenance mode. **Cancel Plan** also ends it. Countdowns use the server clock; open pages re-check every 5-15 seconds, so a cancelled plan disappears quickly. The plan is stored in `instance/maintenance_notice.json` (override with `MAINTENANCE_NOTICE_PATH`).

API: `GET /api/maintenance` (any signed-in user), `POST /api/maintenance` with `{"restart_at": "<ISO time with offset>", "message": "..."}` and `DELETE /api/maintenance` (admin only).

## Project Structure

```text
app_v4.py                  Flask web app and API routes
maintenance_notice.py      Scheduled restart notice and maintenance mode
static/maintenance_notice.js  Reminder pop-ups and countdown injected into every signed-in page
features/                  Feature modules registered on the platform
templates/                 HTML templates
pdf_extract/               PDF Field Extraction app (FastAPI backend + frontend, mounted via a2wsgi)
reports_v4/                Generated report output
platform_config.py         Environment and database configuration
run_service.py             Background run management for file-based reports
requirements.txt           Python dependencies
start_v4_webapp.bat         Windows launcher (restarts port 5001)
static/truck_rate/          Deployed Truck Rate frontend assets
instance/                  Default shared Truck Rate storage
auth_users_v4.json         Login accounts and password hashes
roles_v4.json              Roles and feature grants
feature_settings_v4.json   Dashboard feature settings
```

## API Overview

- `GET /api/features`
- `POST /api/runs`
- `GET /api/runs`
- `GET /api/runs/<run_id>`
- `POST /api/runs/<run_id>/cancel`
- `GET /download/<run_id>/<filename>`
- `POST /api/ar-ap-breakdown/preview`
- `POST /api/ar-ap-breakdown/search`
- `POST /api/offset-invoice/generate`
- `POST /api/archive-currency-invoice/lookup`
- `POST /api/archive-currency-invoice/execute`
- `POST /api/related-office/lookup`
- `POST /api/related-office/company`
- `POST /api/related-office/execute`

Legacy V4 closing report endpoints are still available:

- `POST /api/run`
- `GET /api/status/<run_id>`
- `POST /api/cancel/<run_id>`
- `GET /download/<run_id>`

## Notes

- Local `.env` values are intentionally ignored by Git.
- Generated output is stored under `reports_v4/`.
- Back up account, role, and feature settings files along with shared Truck Rate data before replacing a deployment. `AUTH_CONFIG_PATH` and `ROLE_CONFIG_PATH` can point to account and role files outside the application directory.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Python is not found or a dependency is missing | Install Python 3.10+ and run `python -m pip install -r requirements.txt` with the same interpreter used to launch the app. The Windows launcher prefers `py -3` when available. |
| `FLASK_SECRET_KEY must be configured` | Set a nonempty `FLASK_SECRET_KEY` in the project `.env` or process environment, then restart. |
| Missing database configuration or connection failure | Check the requested profile's database name, shared/per-profile credentials, network access, and MySQL permissions. ORD allocation additionally needs the XC settings above. |
| Sign-in works but no features are accessible | Ask the built-in admin to enable the account and assign a role with the required feature grants. |
| Login does not persist on local HTTP | Use `SESSION_COOKIE_SECURE=false` for local HTTP; use `true` for HTTPS deployment. |
| Port 5001 is already in use | Inspect the listener with `netstat -ano`; stop the intended process before manual startup. The batch launcher stops listeners automatically. |
| Truck Rate save conflicts or fails | Reload the latest data after a revision conflict; for write errors, check `TRUCK_RATE_DATA_PATH` and directory permissions. |
| ZIP points show but boundaries do not | Check the Maps key, vector Map ID, published Postal Code layer, and coverage for the selected ZIP. |
| SQL cannot be terminated | Check that the configured database account can issue `KILL QUERY` for the target query. |
