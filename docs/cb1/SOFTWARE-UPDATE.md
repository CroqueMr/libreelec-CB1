# CB1 Software Update (protocol 1)

The native LibreELEC Updates window exposes one list of published CB1 releases and pre-releases. The signed catalogue authorizes every selectable entry; older authorized entries are labelled Rollback. There is no channel setting, custom server, automatic download/installation, or Studio dependency. Public GitHub release state can suppress entries, never authorize one. The selected detached manifest is independently verified before downloading an archive.

## Build and trust inputs

The implementation is inactive until both **public** files are explicitly supplied for Generic x86_64 builds:

- `config/cb1-update-root.pub`: the Minisign recovery public key (not a private key).
- `config/cb1-update-build.json`: immutable build identity: `schema: 1`, `repo: 1388186965`, `target: "Generic.x86_64"`, `id` matching `CUSTOM_VERSION`, positive integer `sequence`, `security_epoch`, `data_epoch`, `protocol: 1`, and UTC Unix `built_at`.

A partial configuration fails the build. There is no runtime switch or test/public default key. New builds must preserve the recovery public key. An explicitly trusted initial image is required; the R1.3.0 and older images do not enforce this protocol and must not be added to the signed catalogue. Recovery-key replacement requires a separately trusted bootstrap.

Keep the recovery private key offline, and the release private key encrypted on the maintainer's PC. CI must never receive either. A root-signed `policy.json` contains `schema`, `repo`, `epoch`, `issued`, `expires`, `security_floor`, `keys` (array of `id` and `public_key` Minisign base64 values), and `revoked` release IDs. Policy epochs and the security floor cannot regress. The policy lifetime is limited to 366 days. Rotate/revoke release keys by issuing a higher root-signed epoch.

The security epoch of an installable release must equal the root-authorized security floor. Ordinary releases keep the same security epoch. To advance it, publish a new root-signed policy and catalogue together; releases below that floor can no longer be installed. This avoids installing a build that cannot use the policy authorizing it.

## Publication workflow

1. Build the image with the public trust configuration. Validate boot and playback, including the actual initramfs guard and verifier, before signing.
2. Upload the exact update `.tar` and installation image to a draft release. Record the archive asset ID. The installation image is not consumed by the running updater.
3. Run `tools/cb1-update-release.py manifest --archive ... --build ... --root-public ... --extract-vmlinux /path/to/matched/linux/scripts/extract-vmlinux --commit ... --asset-id ... --key-id ... --output release-manifest.json`. The tool checks the packaged SYSTEM build identity and recovery key, then extracts the actual KERNEL and checks its embedded initramfs key and enabled dispatcher. It requires `unsquashfs`, GNU `objcopy` and the matching Linux extraction script. Secure Generic builds use an uncompressed built-in initramfs inside the compressed kernel. Both trust inputs invalidate the relevant build stamps.
4. Sign the manifest with the release key using upstream Minisign. Upload the JSON and its `.minisig`; validate the exact uploaded hashes. Publish only after the maintainer's explicit approval.
5. Export the now-public GitHub release metadata and use `tools/cb1-update-release.py entry --manifest ... --signature ... --release-public ... --public-release ... --manifest-asset ... --signature-asset ... --output ...` to create the catalogue entry, including the actual Release/Pre-release status, signed archive size and manifest digest. Drafts are rejected.
6. Use `tools/cb1-update-release.py catalogue --policy ... --key-id ... --sequence ... --output catalogue.json <entry files>` and sign the catalogue with the authorized release key. Publish the exact four files `policy.json`, `policy.json.minisig`, `catalogue.json`, `catalogue.json.minisig` in one Git commit on the `cb1-update-catalogue` branch. Clients resolve the immutable commit, not individually mutable branch file URLs. Refresh the catalogue before expiry (maximum 31 days), even if no new build is released.

Do not mutate a published build under the same signed identity. Use a new release identity and sequence. A revoked release cannot be selected. A release must have protocol 1 and be above the accepted security floor. The release key cannot lower or replace the root-authorized floor. The public GitHub repository ID is 1388186965.

## Runtime and boot

The settings addon delegates to `cb1-update-manager`. It caches authenticated metadata, downloads to a private temporary directory, independently verifies the manifest/archive, extracts only KERNEL/SYSTEM, and prepares them without writing `/flash`. A second explicit confirmation is mandatory; Kodi playback must be stopped. An on-demand systemd job stops Kodi, backs up userdata, verifies again, atomically arms a pending transaction, and reboots. Cancellation or failed verification cannot create an authorized boot request.

The same native verifier and upstream Minisign are installed in the initramfs. A secure build never falls back to the legacy update dispatcher. The boot guard validates the signed request, archive, prepared components, security floor, current build and incoming SYSTEM before the native compatibility and space checks and any flash write. The incoming SYSTEM must preserve the root public key and contain the secure updater. Native writes are checked and compared with the authorized prepared bytes. Missing MD5 receipts are recreated. Before the first write, a durable transaction marker is recorded; an incomplete write stops normal boot and requires trusted recovery. Interrupted requests are not retried automatically.

## Rollback and recovery limits

`/storage/.cb1-update/trust` is outside Kodi profile snapshots and must never be restored by a software rollback. The same catalogue/manifest checks apply to cached archives. Offline rollback is possible only when the authenticated cached catalogue and policy remain fresh and the exact cached archive/manifest are present. The first manually installed build can be downloaded again from an authorized catalogue; its update archive is not necessarily cached by that installation.

Before updating, with Kodi stopped, the manager backs up userdata (including profiles, databases and add-on settings; thumbnails are reproducible cache and excluded). Media and other storage files are untouched. A rollback across `data_epoch` requires a matching verified profile snapshot. Space for both the current backup and the full restore is checked before confirmation and again after Kodi stops. The destination profile is extracted and synced on storage before arming the update; postboot uses resumable same-filesystem renames before Kodi starts and preserves the previous userdata directory. A profile located on another filesystem or itself mounted is refused before a rollback that would restore it. Installed add-on binaries and externally located files are not snapshotted. Unknown profile file types are refused instead of silently omitting data. After the new build and Kodi service have started, the verified archive is retained in cache; this is a boot-health receipt, not a claim that every video format has been tested. Archive and backup retention consume storage. Explicit cleanup removes only older authenticated update cache entries, retaining the current and most recent previous healthy archive and all profile backups. No user media are removed to make room.

This is not Secure Boot, A/B or a defense against an attacker controlling root, the bootloader, or the complete storage medium. A deliberate hard factory reset/reformat removes persistent trust history. Signed metadata must be fresh and the RTC must be usable; network failure cannot authorize a build. Power loss during in-place flash replacement can prevent boot: keep a trusted external recovery image. No automatic rollback or guarantee of recovery from a broken kernel is claimed.

## Validation

Use disposable test keys only for development. Run the native verifier, transaction and boot-dispatch unit tests; build the specific packages and verify their initramfs payloads. Validate a complete image in an isolated VM, then update and rollback on N100 and Ryzen 7430U, preserving profiles. Do not publish until those gates and maintainer production-key provisioning are complete.
