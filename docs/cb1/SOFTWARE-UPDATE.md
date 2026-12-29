# Updating LibreELEC × CB1

## Install CB1 the first time

R1.4.0 is the first CB1 release with signed updates from Kodi. On an existing compatible LibreELEC installation, put the R1.4.1 `.tar` in `/storage/.update` and restart. For a fresh installation, write the `.img.gz` to a USB drive and boot from it. [Download R1.4.1](https://github.com/CroqueMr/libreelec-CB1/releases/tag/R1.4.1)

## Update from Kodi

1. Open **Settings → LibreELEC → Updates**.
2. Select **Check for updates** to fetch the latest signed catalogue, then open **Available versions**.
3. Choose a version marked **Release** or **Pre-release** and confirm the download.
4. Stop playback and confirm installation. LibreELEC backs up your Kodi profile and restarts to apply the verified update.

The list shows only published builds authorized by the signed catalogue. **Already installed** means the device is on that version. On R1.4.0, choose **Check for updates** first to replace any previously cached catalogue before opening **Available versions**. If Updates is already stuck, restart Kodi and start with **Check for updates**. [Public update catalogue](https://github.com/CroqueMr/libreelec-CB1/tree/cb1-update-catalogue)

## Update from CB1 Studio

Open **System → Software updates** in an authenticated Studio session. Check for updates, choose a version and download it. Stop playback before confirming installation. Studio and Kodi share the same signed catalogue, verification, staged downloads and rollback rules.

## Roll back or switch builds

An eligible older version in **Available versions** is marked **Rollback**. It follows the same download and confirmation steps. Eligibility can depend on the available Kodi profile backup.

To switch builds manually, put a compatible LibreELEC update archive in `/storage/.update` and restart. The manual path uses LibreELEC's compatibility and integrity checks and does not require a CB1 signature. A pending OTA installation takes priority on that boot. A separate USB installer uses its normal installation procedure.

### Switching between R2.3.2 and R3.0.0

A signed upgrade preserves the current settings and saves an R2.3.2 snapshot.
R3 uses data epoch 5 for Abyss and Omniphony settings. A signed rollback
requires a verified snapshot of the exact destination build. A fresh R3
installation without that snapshot cannot safely use this rollback path.

After rollback, edits in R2.3.2 stay active when upgrading again. To recover
the earlier R3 settings, choose **Restore saved settings** under **System →
Software updates** in CB1 Studio. This restores all Kodi userdata together,
including profiles, skin settings, speaker layouts and room correction.
The updater retains the changes made in R2.3.2 in a separate backup.
Manual file installation through `/storage/.update` does not perform this exchange.

### Preserve settings when switching between R2.0 and R2.1

- A signed update from R2.0.0 keeps the current settings and saves a backup for R2.0.0. Circuit assignments refer to stable identifiers. Changing a displayed name preserves the assignment.
- A signed rollback across these versions restores the verified R2.0.0 backup before Kodi starts. Settings and profiles saved in R2.1, including assignments to R2.1-only circuits, remain in the R2.1 backup.
- Updating to the same R2.1 build again keeps changes made in R2.0 by default. To recover the earlier R2.1 settings, stop playback and select **Restore saved settings** under **Settings → LibreELEC → Updates** or **System → Software updates** in Studio. Kodi saves the current settings before restoring the complete snapshot and restarting Kodi. Reconnect to Studio with the password stored in the restored settings.
- Restoring replaces the active Kodi userdata as a unit. The updater retains both versions of the settings and earlier replaced snapshots under `/storage/.cb1-update/backups/`. For a manual switch using `/storage/.update`, back up userdata separately and restore the snapshot compatible with the target version before starting Kodi.

### Flatpak cursor themes

In a Flatpak add-on’s `addon_data/flatpak.*/cursors/<theme>/cursors/` folder,
a cursor name such as `arrow` can link to another cursor in the same folder.
The updater saves each alias as a regular copy, including its size in the
space check. Restoring settings restores those copies. Updating leaves the
original links in place. Broken links, cycles and links outside that folder
still stop the backup. Check the Kodi log for the affected profile path.

### Docker and profile backups

The Docker add-on stores containers, layers and volumes under
`userdata/addon_data/service.system.docker/docker/`. The updater leaves that
directory in place and backs up the add-on settings alongside the rest of the
Kodi profile. Back up Docker volumes separately.

Updates and rollbacks that keep the current profile work with Docker installed.
A rollback across data epochs or **Restore saved settings** replaces the entire
profile. The updater refuses that operation while the Docker data directory is
present because the target build could leave it behind in the previous profile.
Stopping Docker alone does not move its data. Do not delete the directory to
get past this check.

## How Kodi verifies an update

The updater reads the public GitHub release list and the signed catalogue. The catalogue authorizes which builds Kodi can offer. Kodi checks the selected build's signed manifest and archive before installation. Downloads and installations require confirmation.

The client saves the signed catalogue before advancing its accepted revision. If GitHub's publication check is interrupted, unchanged entries that were already confirmed can still be used with cached downloads. Signed withdrawals take effect immediately. New or changed entries wait for a successful publication check.

## Build and trust inputs

The implementation is inactive until both **public** files are explicitly supplied for Generic x86_64 builds:

- `config/cb1-update-root.pub`: the Minisign recovery public key (not a private key).
- `config/cb1-update-build.json`: immutable build identity: `schema: 1`, `repo: 1388186965`, `target: "Generic.x86_64"`, `id` matching `CUSTOM_VERSION`, positive integer `sequence`, `security_epoch`, `data_epoch`, `protocol: 1`, and UTC Unix `built_at`.

The release-specific copies in `config/cb1-release/<release-tag>` are public inputs kept outside the activation paths. See [the release build instructions](BUILD.md#public-secure-update-inputs). A partial configuration fails the build. There is no runtime switch or test/public default key. New builds must preserve the recovery public key. An explicitly trusted initial image is required; the R1.3.0 and older images do not enforce this protocol and must not be added to the signed catalogue. Recovery-key replacement requires a separately trusted bootstrap.

Keep the recovery private key offline, and the release private key encrypted on the maintainer's PC. Use Minisign on the maintainer PC (for example, in WSL). Only the public key and detached signatures are published. A root-signed `policy.json` contains `schema`, `repo`, `epoch`, `issued`, `security_floor`, `keys` (array of `id` and `public_key` Minisign base64 values), and `revoked` release IDs. Policy epochs and the security floor cannot regress. The policy is permanent. Rotate/revoke release keys by issuing a higher root-signed epoch.

The security epoch of an installable release must equal the root-authorized security floor. Ordinary releases keep the same security epoch. To advance it, publish a new root-signed policy and catalogue together; releases below that floor can no longer be installed. This avoids installing a build that cannot use the policy authorizing it.

## Publication workflow

1. Build the image with the public trust configuration. Validate boot and playback, including the actual initramfs guard and verifier, before signing.
2. Upload the exact update `.tar` and installation image to a draft release. Record the archive asset ID. The installation image is not consumed by the running updater.
3. Run `tools/cb1-update-release.py manifest --archive ... --build ... --root-public ... --extract-vmlinux /path/to/matched/linux/scripts/extract-vmlinux --commit ... --asset-id ... --key-id ... --output release-manifest.json`. The tool checks the packaged SYSTEM build identity and recovery key, then extracts the actual KERNEL and checks its embedded initramfs key and enabled dispatcher. It requires `unsquashfs`, GNU `objcopy` and the matching Linux extraction script. Secure Generic builds use an uncompressed built-in initramfs inside the compressed kernel. Both trust inputs invalidate the relevant build stamps.
4. On the maintainer PC, sign the manifest with `minisign -S -s /path/to/release.key -m release-manifest.json`. Upload the JSON and its `.minisig`; validate the exact uploaded hashes. Publish only after the maintainer's explicit approval.
5. Export the now-public GitHub release metadata and use `tools/cb1-update-release.py entry --manifest ... --signature ... --release-public ... --public-release ... --manifest-asset ... --signature-asset ... --output ...` to create the catalogue entry, including the actual Release/Pre-release status, signed archive size and manifest digest. Drafts are rejected.
6. Use `tools/cb1-update-release.py catalogue --policy ... --key-id ... --sequence ... --output catalogue.json <entry files>` and sign it on the maintainer PC with `minisign -S -s /path/to/release.key -m catalogue.json`. Publish the exact four files `policy.json`, `policy.json.minisig`, `catalogue.json`, `catalogue.json.minisig` in one Git commit on the `cb1-update-catalogue` branch. Clients resolve the immutable commit, not individually mutable branch file URLs. Advance the catalogue sequence when its contents change. An empty signed catalogue withdraws all entries. No periodic renewal is needed. Replace a private prototype's expiring policy with a higher root-signed epoch. The verifier rejects expiring metadata rather than granting it permanent validity.

Do not mutate a published build under the same signed identity. Use a new release identity and sequence. A revoked release cannot be selected. A release must have protocol 1 and be above the accepted security floor. The release key cannot lower or replace the root-authorized floor. The public GitHub repository ID is 1388186965.

## Runtime and boot

The settings addon delegates to `cb1-update-manager`. It caches authenticated metadata, downloads to a private temporary directory, independently verifies the manifest/archive, extracts only KERNEL/SYSTEM, and prepares them without writing `/flash`. A second explicit confirmation is mandatory; Kodi playback must be stopped. An on-demand systemd job stops Kodi, backs up userdata, verifies again, atomically arms a pending transaction, and reboots. Cancellation or failed verification cannot create an authorized boot request.

The same native verifier and upstream Minisign are installed in the initramfs. An OTA transaction uses `/storage/.cb1-update/pending` and never falls back to a manually staged update if verification fails. The boot guard validates the signed request, archive, prepared components, security floor, current build and incoming SYSTEM before the native compatibility and space checks and any flash write. The incoming SYSTEM must preserve the root public key and contain the secure updater. Native writes are checked and compared with the authorized prepared bytes. Missing MD5 receipts are recreated. Before the first write, a durable transaction marker is recorded; an incomplete write stops normal boot and requires trusted recovery. Interrupted requests are not retried automatically.

## Rollback and recovery limits

`/storage/.cb1-update/trust` is outside Kodi profile snapshots and must never be restored by a software rollback. The same catalogue/manifest checks apply to cached archives. Offline rollback is possible only when the cache matches the most recently accepted signed catalogue and policy and the exact cached archive and manifest are present. The first manually installed build can be downloaded again from an authorized catalogue; its update archive is not necessarily cached by that installation. Cleanup uses the predecessor recorded by the last successful installation. It preserves the cache while an update is pending or when no predecessor has been recorded.

Before updating, with Kodi stopped, the manager backs up userdata (including profiles, databases and add-on settings; thumbnails are reproducible cache and excluded). Media and other storage files are untouched. A rollback across `data_epoch` requires a matching verified profile snapshot. Space for both the current backup and the full restore is checked before confirmation and again after Kodi stops. The destination profile is extracted and synced on storage before arming the update; postboot uses resumable same-filesystem renames before Kodi starts and preserves the previous userdata directory. A profile located on another filesystem or itself mounted is refused before a rollback that would restore it. Installed add-on binaries and externally located files are not snapshotted. Unknown profile file types are refused instead of silently omitting data. After the new build and Kodi service have started, the verified archive is retained in cache; this is a boot-health receipt, not a claim that every video format has been tested. Archive and backup retention consume storage. Explicit cleanup removes only older authenticated update cache entries, retaining the current and most recent previous healthy archive and all profile backups. No user media are removed to make room.

R2.0 uses data epoch 2. R2.1 requires data epoch 3 because its newer Studio profile formats cannot be opened by R2.0. R2.2 uses data epoch 4 because R2.1 cannot read profiles using the new ST 2094-10 or dynamic expansion mappings. Bump the data epoch when a release can write userdata that a supported rollback target cannot read. A signed rollback across data epochs requires the verified snapshot captured on upgrade.

This is not Secure Boot, A/B or a defense against an attacker controlling root, the bootloader, or the complete storage medium. A deliberate hard factory reset/reformat removes persistent trust history. A client that has already accepted newer metadata rejects an older epoch or sequence. A fresh install or a client that has never seen the replacement can accept older signed metadata, including while disconnected. A permanent catalogue does not guarantee that the server delivered the latest revision. An inaccurate device clock does not affect metadata acceptance. Power loss during in-place flash replacement can prevent boot: keep a trusted external recovery image. No automatic rollback or guarantee of recovery from a broken kernel is claimed.

## Validation

Use disposable test keys only for development. Run the native verifier, transaction and boot-dispatch unit tests; build the specific packages and verify their initramfs payloads. Validate a complete image in an isolated VM, then update and rollback on N100 and Ryzen 7430U, preserving profiles. Do not publish until those gates and maintainer production-key provisioning are complete.
