# Setup languages

These are unmodified Team Kodi Piers language add-ons from the official Kodi mirror.
The original URLs and checksums are recorded in [sources.json](sources.json).
Their PO sources include translator credits. English ships in Kodi.

The first setup page appears before the network is configured. Installing
these resources in the system image lets Kodi continue in the selected
language when the user skips network setup. A later update installed by
the user stays under the profile. Setup never writes to the user add-on tree.

To update one locale, replace its ZIP with the corresponding Piers release
and update its source URL and SHA-256. Run the package test and verify the
language change from a fresh profile without network connectivity.
