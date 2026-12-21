---
title: Backup and upgrade
description: Back up and restore Logchef SQLite state, deploy flake updates, and verify migrations safely.
---

# Backup and upgrade

Log data remains in ClickHouse or VictoriaLogs. Logchef's SQLite database holds
application metadata such as users, teams, sources, saved queries, dashboards,
and settings, so protect it before an upgrade.

## Understand the state path

The module configures `/var/lib/logchef/logchef.db` inside the service. Because
the unit uses `DynamicUser=true` and `StateDirectory=logchef`, the same state is
visible to the host administrator at:

```text
/var/lib/private/logchef/logchef.db
```

Do not change `services.logchef.settings.sqlite.path`; the module owns it.

## Create a consistent backup

Stopping Logchef briefly is the simplest way to make a consistent file backup:

```console
sudo systemctl stop logchef
sudo install -d -m 0700 /var/backups/logchef
sudo install -m 0600 /var/lib/private/logchef/logchef.db \
  /var/backups/logchef/logchef.db-YYYY-MM-DD
sudo systemctl start logchef
systemctl is-active logchef
```

Copy the backup to storage with an independent failure domain and test restores
periodically. The runtime secret files are not part of SQLite; back up their
encrypted source through the secret manager that owns them.

## Upgrade

Your consuming configuration's `flake.lock` records the exact revision of this
flake. An upstream release or a merge to `master` does not change that pin.
Updating the input and deploying the resulting configuration can change the
Logchef binary and run database migrations at service startup. `master`
tracks reviewed upstream releases and can include breaking upstream changes.

Keep the lock file under version control. To stay on the current version,
leave its Logchef pin unchanged. To select a published release explicitly,
use its Git tag in the input URL (`github:oddship/logchef-nix/<tag>`), then
review the resulting lock diff. Check the repository's GitHub Releases page
for tags that have actually been published.

NixOS `system.stateVersion` does not pin this package or prevent upstream
migrations. Rolling back a NixOS generation restores the old binary, not the
old database schema. Keep a matching database backup and configuration lock.

Review the generated upstream-update pull request and release notes first. On
the NixOS configuration repository that consumes this flake:

```console
nix flake lock --update-input logchef
sudo nixos-rebuild dry-build --flake .#logs
```

Create the SQLite backup, then deploy and inspect the new boot's logs:

```console
sudo nixos-rebuild switch --flake .#logs
systemctl status logchef --no-pager
journalctl -u logchef -b --no-pager -n 100
curl --fail http://127.0.0.1:8125/
```

Exercise login and one query against each datasource. A successful HTTP fetch
proves that the UI is served, but not that OIDC, credentials, migrations, or
backend queries work.

## Upgrading from v2.6.1 to v2.7.0

Back up metadata before deploying. Startup applies SQLite migrations 000039,
000040 and 000041, or Postgres migrations 000013, 000014 and 000015. The
backup procedure above covers the module's SQLite deployment. If you manage
a Postgres metadata store separately, take and verify a Postgres backup.

Review these compatibility changes before updating the input:

- Collection links become `pin` or `managed`. Some existing shared links lose
  delegated edit permission. Run the read-only audit query in the upstream
  upgrade notes before deploying. After upgrading, admins can review **Library
  > All queries > Links that lost delegation** and restore intended delegation.
- Save dashboard edits before deployment and reload open browser tabs
  afterward. Dashboard update scripts must send the current `revision`.
  Schema 2 clients must declare their supported schema and features, and
  scripts must fetch individual dashboards to read panel blobs.
- CLI variables are typed and rendered by the server. Remove pre-quotes from
  values, for example change `--var "d='2026-11-12'"` to
  `--var d=2026-11-12`. Built-in macro names are reserved.
- ClickHouse alerts with settings that allow partial results now fail
  evaluation. Review those queries and apply the safe settings described by
  upstream before relying on alert delivery after the upgrade.

Read the [complete upstream v2.7.0 upgrade notes](https://github.com/mr-karan/logchef/blob/v2.7.0/CHANGELOG.md#270---2026-11-15)
for the audit SQL, API changes, alert settings, and multi-replica rollout
behavior. After deployment, check login, queries, dashboard saves, collection
permissions, and affected alerts. A package build and a fresh-database VM
smoke test do not validate an existing deployment's migration or scripts.

## Upgrading from v2.7.0 to v2.8.x

Plan downtime and take a consistent metadata backup. Stop every old replica
before starting the first new one: Alerting v2 does not support a rolling
upgrade. Startup applies 18 migrations per metadata store, SQLite 000042
through 000059 or Postgres 000016 through 000033. Treat them as forward-only.
The alert migrations move rule targets into destinations, and down migrations
do not restore the old targets. Rollback requires the old binary, matching
configuration lock, and the pre-upgrade database backup.

The v2.8.1 and v2.8.2 patch releases add no further migrations over v2.8.0;
upgrading directly from v2.7.0 still runs the v2.8.0 migrations.

Before deploying, review these changes:

- Alert API clients must replace `recipient_user_ids` and `webhook_urls`
  with `destination_ids`, and use notification-destination routes for webhook
  tests. Pending delivery retries are dropped during migration. Existing
  webhooks keep payload version 1, but receivers should deduplicate the new
  `Logchef-Delivery-Id` because delivery is at least once.
- Remove `alerts.evaluation_interval` and
  `LOGCHEF_ALERTS__EVALUATION_INTERVAL`. At least one replica needs
  `jobs.enabled = true` and `alerts.enabled = true` for evaluations and
  notifications. A stored `alerts.enabled` setting overrides the file and
  environment at startup. Verify SMTP in the admin settings if sending email.
- Every query is recorded with its full text in the audit log and, by
  default, a JSON server log line. Review query privacy and log shipping.
  Audit retention defaults to 30 days and 1,000,000 rows; configure bounds
  for your query volume. `audit.log_events = false` disables the JSON log
  line, not storage of the event in the metadata database.
- Reissue scoped tokens as needed for saved views, destinations, and reports;
  OAuth clients may need to authenticate again. Reading audit events requires
  a global admin with the appropriate access. Query Activity API scripts
  must handle the new payload; the old `/admin/query-activity` route is removed.
- Exported custom source headers now refer to environment variables through
  `header_secret_refs`. Supply every referenced secret at runtime. Missing
  values prevent provisioning startup. Keep provisioning and credentials out
  of the Nix store using the module's runtime secret options.
- A Loki source grants linked teams access to the whole tenant; its default
  selector is not an access restriction. Review source access and shared
  dashboard edit permissions, and reload browser tabs after deployment.

Read the [complete upstream v2.8 upgrade notes](https://github.com/mr-karan/logchef/blob/v2.8.2/CHANGELOG.md#upgrade-notes)
and the v2.8.1/v2.8.2 fixes before deploying. Verify login, queries, alerts,
notification delivery, reports, provisioning, and token access after startup.
Package and fresh-database VM checks do not establish that a production
database upgrade or existing integrations will succeed.

## Upgrading from v2.8.2 to v2.8.3

There are no additional database migrations from v2.8.2. If upgrading from
before v2.8.0, follow the downtime and backup plan above first.

Review these integration and permission changes before deployment:

- Alert test and backtest endpoints now require `alerts:read` instead of
  `alerts:write`. A token with only the write scope can no longer call them;
  update the token's scopes for integrations using these endpoints.
- MCP `get_alert_history` returns an object containing `alert` and `history`
  instead of a bare list. Update clients expecting the earlier response shape.
- Collection owners can invite members without global admin rights and change
  member roles. Review whether that delegated permission fits your deployment.
- OAuth clients can request `destinations:read` and `dashboards:read`. Existing
  OAuth, CLI, or MCP connections must sign in again to acquire these scopes.
  Access still follows the caller's permissions; an admin's OAuth token does
  not bypass dashboard team and source access.

Read the [complete upstream v2.8.3 changelog](https://github.com/mr-karan/logchef/blob/v2.8.3/CHANGELOG.md#283---2026-11-26)
for query behavior, diagnostics, and CLI changes. This flake packages the
server, so update a separately installed CLI through its own release process.
After deployment, exercise affected alert calls, MCP history reads, collection
membership management, and OAuth connections. Package and VM checks do not
validate custom integrations or production access policies.

## Upgrading from v2.8.x to v2.9.0

Take a consistent metadata backup before deployment. From v2.8.2 or v2.8.3,
startup applies SQLite migrations 000060 through 000062 or Postgres 000034
through 000036. They update the default AI model, allow Alertmanager
destinations, and add OAuth write grants. Earlier versions also need the
migration plans above. Keep the old binary, configuration lock, and matching
pre-upgrade database backup together for rollback.

Review these changes before updating the flake input:

- Account, token, service-account and system-settings writes require a browser
  session. Bearer tokens, including wildcard tokens, receive `session_required`.
  Move affected automation to the web UI; do not emulate browser sessions in
  scripts. New tokens cannot request `tokens:write`, `users:write`, or
  `settings:write`. Existing tokens retain other permissions and scoped reads.
- Session-only writes require a matching browser Origin and JSON content type.
  Review `server.public_url` behind a proxy that rewrites Host and
  `server.browser_url` when the browser uses a different origin.
- Only collection owners and editors can change shared collections. Members
  can still read and run queries. Review roles and integrations, including
  the v2.8.3 scope and MCP response changes above when upgrading directly.
- Access and configuration writes now commit with audit events. Audit storage
  failures roll changes back with HTTP 503 and can prevent provisioning or
  admin setup at startup. Restore audit storage before retrying. Source updates
  can also return HTTP 409 after a concurrent edit; reload before retrying.
- Postgres metadata databases must use UTF-8. Check `SHOW server_encoding`
  before upgrading a separately managed Postgres deployment.
- The AI model migration changes an exact stored `gpt-4o` with an OpenAI base
  URL (or a stored blank base URL) to `gpt-6-luna`. Custom endpoints and model variants keep
  their values. Review file, environment, stored `ai.model`, and
  `ai.ask_chef_model` settings separately, plus `ai.reasoning_effort` for other
  reasoning models. Upstream reports the OpenAI `gpt-4o` API shutdown date as
  14 January 2027.
- OAuth CLI alert writes require an explicit temporary grant on the consent
  screen. Grants default to 24 hours and can be revoked in Connected Apps.
  Review `auth.oauth.allow_writes`, stored `oauth.writes_enabled`, and
  `oauth.allow_dcr_writes` (false by default). MCP tools remain read-only.
- Stable builds check `https://updates.logchef.app/v1/latest.json` daily. To
  opt out, set `server.check_updates = false` or supply
  `LOGCHEF_SERVER__CHECK_UPDATES=false` at runtime.

Read the [complete upstream v2.9.0 upgrade notes](https://github.com/mr-karan/logchef/blob/v2.9.0/CHANGELOG.md#upgrade-notes).
The flake packages the server; CLI output and write commands depend on a
separately installed compatible CLI release. After deployment, check login,
account and token administration, collection roles, alert delivery, audit
storage, source updates, OAuth connections, and AI configuration. A package
build and a fresh-database VM test do not validate these changes against an
existing database or custom integration.

## Restore

First roll the NixOS configuration and its flake lock back to the version that
created the backup. Then stop Logchef and restore the database while preserving
the ownership expected by a dynamic user:

```console
sudo systemctl stop logchef
sudo install -o nobody -g nogroup -m 0600 \
  /var/backups/logchef/logchef.db-YYYY-MM-DD \
  /var/lib/private/logchef/logchef.db
sudo systemctl start logchef
journalctl -u logchef -b --no-pager -n 100
```

Keep the failed database under a different filename until the restore is
verified. Do not restore an older schema underneath a newer binary unless the
upstream release notes explicitly say that downgrade is supported.
