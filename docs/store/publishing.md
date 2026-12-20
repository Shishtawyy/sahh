# Publishing to the Microsoft Store

Sahh is published on the Microsoft Store as package `Shishtawy.Sahh`, publisher
`CN=9743A341-1F21-4640-B65C-5FCF540AF089`, publisher display name Shishtawy, Store ID
`9NZ1MNM1587S`; version 0.1.0 is live on its
[Store page](https://apps.microsoft.com/detail/9NZ1MNM1587S). The release workflow builds an
unsigned MSIX with that identity; the Store signs it after certification ([ADR 0025](../adr/0025-microsoft-store-msix-package.md)). The MSIX is a
workflow artifact only: unsigned, it cannot be installed by users, so it is never attached to a
GitHub release.

## Steps for each release

1. **Get the package.** After the Release workflow for the tag (for example `v0.1.0`) has
   finished, open the run under Actions, Release, and download the artifact
   `sahh-msix-<version>`. Unzip it to get `Sahh-<version>.msix`. Check that the run's
   "Register the Store package" step shows no warning; if it does, the package was built and
   validated but not started, and the notes of that run say why.
2. **Create a submission.** In [Partner Center](https://partner.microsoft.com/dashboard), open
   Apps and games, Sahh, and choose **Update** on the last submission. (The first submission,
   for 0.1.0, used **Start your submission**.)
3. **Pricing and availability.** Free, all markets, public visibility. Leave the release date as
   "as soon as possible after certification" unless the GitHub release should go first.
4. **Properties.** Category Productivity. Leave the product declarations unticked unless one is
   true; Sahh depends on no driver or NT service. Set the **privacy policy URL**
   to `https://github.com/Shishtawyy/sahh/blob/main/PRIVACY.md`, the website to
   `https://github.com/Shishtawyy/sahh` and the support contact to
   `https://github.com/Shishtawyy/sahh/issues`.
   The policy must be readable without signing in: while the repository is private, publish
   `PRIVACY.md` at a public address first and give that one.
5. **Age ratings.** Complete the IARC questionnaire: the app is a utility, shares no location,
   has no user-to-user communication, no purchases and no user-generated content shared with
   others. The expected result is the lowest rating in every system (3+ / Everyone).
6. **Packages.** Upload `Sahh-<version>.msix`. Partner Center validates the identity against the
   reservation; a mismatch means the manifest in `release/windows/msix/AppxManifest.xml` was
   changed. Device families: Desktop only.
7. **Store listings.** Add English (United States) from the package, then, under **Manage
   additional languages**, add Arabic, since the package declares only English resources. Fill
   each listing from [`docs/store/listing.md`](listing.md): product name, short description,
   description, features, search terms, "What's new in this version" and the screenshots it
   lists. The Arabic listing uses the name "Sahh - صح".
8. **Submission options.** Under "Restricted capabilities", explain `runFullTrust`: "Sahh is a
   desktop tray application packaged from its Win32 build. It needs full trust to watch the
   clipboard, register global hotkeys and send the copy and paste keystrokes of the wrong-layout
   fix to the active window."
9. **Notes for certification.** "Sahh runs in the notification area; open it from the tray icon.
   To test clipboard repair, copy reversed Arabic, such as a line of
   tests/fixtures/documents/reportlab-amiri__pdfminer.txt in the public repository, and choose
   Fix in the prompt. Sahh makes no network requests."
10. **Submit.** Choose **Submit to the Store** and follow the certification report. A rejection
    names the policy; record fixes as a new commit and a new tag, since every package needs a
    higher version.

## The privacy policy

[`PRIVACY.md`](../../PRIVACY.md) is the policy the Store links to. Its URL on the `main` branch
must stay valid, and a change to what Sahh stores or opens must change the policy in the same
pull request.
