<!--
Draft for wiki.nura.eco: "Xiaomi POCO X4 Pro 5G (xiaomi-veux)".
Paste the MediaWiki text below into a new page. Replace REPO-URL with the
GitHub repository's address and check the feature table against README.md.
-->

```mediawiki
{{Infobox device
| manufacturer = Xiaomi
| name = POCO X4 Pro 5G
| codename = xiaomi-veux
| image = 
| imagecaption = 
| releaseyear = 2022
| originalsoftware = Android 11 (MIUI 13)
| chipset = Qualcomm Snapdragon 695 (SM6375)
| cpu = Octa-core (2x 2.2 GHz Cortex-A78, 6x 1.8 GHz Cortex-A55)
| gpu = Adreno 619
| display = 1080x2400 AMOLED, 120 Hz
| storage = 64/128/256 GB UFS
| memory = 6/8 GB
| architecture = aarch64
| type = handset
| category = testing
| booting = yes
| mainline = yes
| screen = yes
| touch = yes
| flashing = yes
| usbnet = yes
| battery = yes
| 3d = yes
| accel = 
| audio = partial
| bluetooth = yes
| camera = no
| gps = yes
| mobiledata = no
| sms = no
| calls = no
| wifi = yes
| fde = 
| status = 
| sd = yes
| haptics = 
}}

== Contributors ==
* REPO-URL owner (AI-assisted port, see the repository's AI-ASSISTED.md)

== Notes ==
* This is an '''AI-assisted''' port: most code and documentation were written by an AI assistant (Claude, by Anthropic), directed, reviewed and tested on hardware by a human.
* Only the '''POCO X4 Pro 5G''' is supported. The Redmi Note 11 Pro 5G and Redmi Note 11E Pro share the codename but were never tested.
* Nura runs from a '''microSD card'''. Only <code>boot_b</code> and <code>vendor_boot_b</code> are flashed; Android stays on slot <code>_a</code>.
* <code>fastboot boot</code> is disabled by Xiaomi's bootloader, so images must be flashed.
* Only the <code>k6s_38_0c_0a</code> display panel is supported.
* Firmware and the modem's EFS data must be copied from your own phone (root needed once).

== What works ==
* Display (120 Hz), touchscreen, GPU (Mesa freedreno)
* Wi-Fi, Bluetooth, GPS (via a QMI LOC to NMEA bridge)
* Speakers, battery, charging up to 15 W, USB-C host and gadget modes
* Waydroid

== What doesn't work yet ==
* SIM, calls, SMS, mobile data (needs IPA)
* Headphone jack, earpiece and microphones
* Cameras, fingerprint, NFC, IR, sensors
* Installing to internal storage (UFS)
* Marking slot <code>_b</code> as successfully booted: the phone falls back to Android after a few boots; <code>fastboot set_active b</code> fixes it

== Installation ==
Follow INSTALL.md in REPO-URL. In short:
# Back up <code>persist</code>, <code>modemst1</code>, <code>modemst2</code>, <code>fsc</code>, <code>fsg</code>.
# Run <code>tools/extract-firmware.py</code> on Android (root).
# Write the SD image, flash <code>boot_b</code> and <code>vendor_boot_b</code> with <code>tools/flash-veux.sh</code>.
# Add the firmware archive to the SD card and reboot.

== Going back to Android ==
<pre>fastboot set_active a</pre>

== See also ==
* REPO-URL: packages, kernel patches, tools and detailed porting notes
* [[Qualcomm Snapdragon 695 (SM6375)]]
```
