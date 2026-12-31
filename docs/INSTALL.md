# Putting FLX-Pad on an iPad

FLX-Pad is not in the App Store. Every way below is free and signs the app with your own Apple ID,
which Apple allows for personal use with these limits:

- the app runs for **7 days**, then has to be renewed (how depends on the way chosen);
- at most 3 such apps on a device, and 10 new app identifiers a week.

On the iPad, each of them needs **Developer Mode** (Settings → Privacy & Security → Developer Mode,
the iPad restarts) and, after the first install, your Apple ID **trusted** under Settings → General →
VPN & Device Management.

| Way | Computer | Renewing every 7 days | Checked by this project |
| --- | --- | --- | --- |
| [Xcode](#xcode-on-your-own-mac) | a Mac | run one command again, iPad on the cable | yes, on an iPad Air with iPadOS 26 |
| [iloader](#iloader) | Mac, Windows or Linux | import the file again, iPad on the cable | no |
| [SideStore](#sidestore) | any, once, to set it up | on the iPad itself, over Wi-Fi | no |
| [AltStore Classic or Sideloadly](#altstore-classic-and-sideloadly) | Mac or Windows | from the computer, over Wi-Fi or cable | no |

The app file for the last three is `FLXPad.ipa` from the latest
[release](https://github.com/akaashdash/flx-pad/releases/latest). It is unsigned: the tool signs it.

## Xcode on your own Mac

Nothing but Apple's own tools and this repository.

1. Install Xcode from the App Store, open it once, and add your Apple ID under Xcode → Settings →
   Accounts. Note the ten-character team id of your Personal Team there.
2. Install [Homebrew](https://brew.sh), then `brew install xcodegen`.
3. Clone this repository, plug in the iPad, unlock it and tap Trust.
4. From the repository's folder:

   ```sh
   tools/install_on_ipad.sh <team id>
   ```

   The first time, the Mac asks for its login password several times (answer Always Allow), and the
   app will not open until your Apple ID is trusted on the iPad (see the top). Run it again then.
5. Every 7 days, plug the iPad in and run the same command.

## iloader

[iloader](https://github.com/nab138/iloader) is an open-source program for Mac, Windows and Linux
that signs an app file with your Apple ID and puts it on a connected device. Use its **Import any
IPA** with `FLXPad.ipa`; do the same again every 7 days. On Windows it needs Apple's iTunes
(from apple.com, not the Microsoft Store) to reach the iPad.

## SideStore

[SideStore](https://sidestore.io) is an app store that lives on the iPad and renews its apps there,
with no computer after the first set-up. It is the most convenient once it runs and the most
fiddly to get running; it counts as one of the 3 apps.

- **Set-up:** follow [SideStore's own guide](https://docs.sidestore.io/docs/installation/install),
  which changes often. In short: iloader on a computer installs SideStore, and a VPN app on the iPad
  (WireGuard with SideStore's configuration) lets it talk to the iPad's own install service.
- **Add FLX-Pad:** in SideStore, add this source, then install FLX-Pad from it. Updates then appear
  in SideStore.

  ```
  https://github.com/akaashdash/flx-pad/releases/latest/download/source.json
  ```

  Or open `FLXPad.ipa` with the **+** at the top of My Apps.
- **State at the end of December 2026:** SideStore's issue tracker has many reports since late
  November of its Apple ID sign-in failing (errors -20970 and -29004), without an official fix yet.
  Without the sign-in nothing can be installed or renewed. Check
  [its issues](https://github.com/SideStore/SideStore/issues) before spending time on it.
- **Your Apple ID:** SideStore's documentation recommends a separate Apple ID made for this purpose,
  because shared sign-in helper servers have led to locked accounts before. The same advice is
  sensible for iloader, AltStore and Sideloadly.

## AltStore Classic and Sideloadly

Both install and renew from a program on a Mac or Windows PC, over Wi-Fi or the cable:
[AltStore Classic](https://altstore.io) (open source; it reads the same source address as SideStore)
and [Sideloadly](https://sideloadly.io) (free, not open source). Follow their own guides and give
them `FLXPad.ipa`.

## After installing

Continue with step 2 of [the README](../README.md#set-it-up): the Mixxx mappings, the cable, and the
iPad settings worth changing.
