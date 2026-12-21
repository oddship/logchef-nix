---
title: Release checklist
description: Review, verify, and safely publish automated Logchef release updates.
---

# Release checklist

This repository tracks official Logchef Linux release binaries rather than a moving branch. A release update should leave a reviewer with the upstream release URL, both archive hashes, and passing integration checks.

## Update

1. Read the upstream release notes and inspect changes to configuration, migrations, provisioning, and the build workflow.
2. Run `./update.sh` to refresh `release.json` and user-facing version references.
3. Review the SHA-256 digests for the amd64 and arm64 archives against the upstream release metadata and published checksums. The updater rejects missing assets or digests and changed digests for the already pinned version.
4. Review the generated diff, upstream source tag and release workflow. Nix verifies the archive hashes when building each native package.

The scheduled GitHub Actions workflow performs the same update automatically.
It checks the upstream stable-release API once per day, opens a versioned PR
when the tag changes, and leaves the merge decision with a maintainer. Use
**Run workflow** for an immediate check.

## Verify

```console
nix fmt
nix flake check -L
nix build .#logchef
```

The checks cover the installed binary's native ELF and command-line smoke checks, module evaluation, and an x86_64 NixOS VM. Build the aarch64 package on native aarch64 hardware or with a trusted remote builder before publishing a release.

The VM test starts the service with a secret generated at runtime, fetches the embedded UI, confirms that SQLite state is created, and checks several systemd sandbox properties, and verifies service restart and database persistence. It deliberately does not start ClickHouse or ZITADEL.

## Publish safely

Before merging an update with breaking changes, add version-specific upgrade
notes to the backup and upgrade guide and link them prominently from the
README. Include database migrations, permission changes, configuration and
API changes, and rollback requirements. Keep the update PR as a draft while
the upgrade decision is pending.

Prepare a draft GitHub Release for the reviewed flake revision. Use a version
tag matching the packaged Logchef release when publishing its first flake
release. Release notes must summarize the upgrade impact and link to both
this repository's upgrade guide and the upstream changelog. Do not publish a
tag or mark the release latest before the intended commit is merged and its
checks pass. When publishing, target the reviewed merged commit, not a
moving branch. Retain published tags so consumers can keep using them.

Package and VM checks validate the build and a fresh deployment. They do not
prove that an existing metadata database, custom scripts, or alerts are
compatible with an upstream upgrade. Record that distinction in release notes.

Back up `/var/lib/logchef/logchef.db` before deploying a release that may contain migrations. Keep secrets in a runtime secret manager, and verify that no generated TOML, environment file, or command line contains them.

The package trusts the upstream build process and declares binary-native provenance. It does not independently compile or repeat upstream unit tests. The native checks validate the actual pinned artifact; a successful build is not proof of upgrade compatibility.
