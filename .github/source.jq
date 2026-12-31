# AltStore / SideStore source; fields for both the 2.x format (versions, appPermissions) and the legacy one.
{
  name: "FLX-Pad",
  identifier: "io.github.akaashdash.flxpad.source",
  sourceURL: "https://github.com/\($repo)/releases/latest/download/source.json",
  iconURL: $icon,
  apps: [{
    name: "FLX-Pad",
    bundleIdentifier: "io.github.akaashdash.flxpad",
    developerName: "akaashdash",
    subtitle: "DDJ-FLX4-style DJ controller for Mixxx",
    localizedDescription: "Multitouch DJ controller for iPad that sends the MIDI messages of a Pioneer DDJ-FLX4 to a computer, over a USB cable or Wi-Fi. Works with Mixxx's DDJ-FLX4 mapping and the mappings of this project.",
    iconURL: $icon,
    tintColor: "#FF8C00",
    category: "entertainment",
    versions: [{ version: $version, buildVersion: $build, date: $date, size: $size, downloadURL: $url, minOSVersion: "16.0" }],
    version: $version,
    versionDate: $date,
    downloadURL: $url,
    size: $size,
    appPermissions: {
      entitlements: [],
      privacy: { NSLocalNetworkUsageDescription: "FLX-Pad sends MIDI to your computer over the local network (rtpMIDI)." }
    }
  }],
  news: []
}
