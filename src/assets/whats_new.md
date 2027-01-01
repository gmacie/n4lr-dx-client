# What's new in LRspots

<!-- Newest first. One "## <version>" heading per release, then a few lines
     each. The app shows the sections newer than the last one you saw, once,
     after an upgrade (Help > What's new shows them any time), and the
     GitHub release for that version starts with the same text. -->

## 0.9.34

- **The CQ DX Marathon has its own tab** (it was on the DXCC tab). Turn it on
  in Settings > This app > Award tabs. Spots of a country or zone you haven't
  worked this year are highlighted in teal.
- **The Marathon Challenge**: a switch on the Marathon tab counts the same
  countries and zones again on each of 80 to 10 m (WARC included), with a
  column and zone row per band and the Challenge score. Spots new on their
  band are highlighted in light green.
- **Hide the NCDXF beacons** (Block tab): the 18 NCDXF/IARU beacons on their
  five frequencies no longer fill Live Spots. The same calls elsewhere still
  show. The list is in ncdxf_beacons.json if it ever changes.
- Alarms can use New Marathon country / zone and New Marathon Challenge band
  country / zone under Needed for me.
- A Full LoTW download no longer drops the Marathon countries from your ADIF
  imports.

## 0.9.33

- **Click a band's name on Live Spots to see only that band** (spots and
  highlights); click it again for all your bands. The tick boxes still show or
  hide bands as before, and the band panel is narrower.
- **Highlighted lines keep a spot heard near you.** When a needed station was
  spotted on your continent, a newer spot of it from farther away no longer
  replaces the highlighted line at the top (it still shows in the list below).
  A newer spot from your continent does. Your continent comes from your callsign.
- The Welcome screen for new users also asks for the cluster password (for
  nodes that want one) and, if you like, your Name and QTH.

## 0.9.32

- **New States tab: WAS**, the 50 US states from LoTW and your ADIF, by mode
  (Mixed, CW, Phone, Digital) and band, with the 5BWAS count. LoTW sends the
  state with each confirmation: tick **Full download** in Sync LoTW once to get
  the ones you already have. Spots of a state you still need are lavender (WAS)
  on Live Spots; the States tab can be turned off in Settings > This app.
- **WAS for one place**: "Count QSOs made from" on the States tab, like a LoTW
  WAS award account (for example N4LR in MS). LoTW says where you were for each
  QSO; ones that don't say count everywhere.
- **State filter on your node** (States tab, CC Cluster nodes): like CC User's
  State tab. Tick states, pick DX State or Spotter State, a band or All, Pass or
  Reject, then Tell. Ask reads what the node has.
- **Alarms have a US state field** (DX station's state or province), and
  "Needed state (WAS)" under Needed for me. They work with the States tab off.
- **Cancel sync** in the LoTW window. When LoTW is busy it now counts down to
  each retry ("Try 2 of 4 in 87 seconds") and Cancel stops it within a second;
  what was already downloaded is kept.
- A tribute on the Help tab to Lee Sawkins, VE7CC, author of CC User and CC
  Cluster, whose work inspired LRspots.

## 0.9.31

- **Your station details for the node**: Name and QTH on Settings > This app
  (both optional), with your grid from My grid. LRspots sends them at every
  login with each server's own commands: SET/NAME, SET/QTH and SET/QRA on CC
  Cluster and DXSpider, SET STATION NAME / QTH / GRID on AR-Cluster, and
  SET GRID on GoCluster. The node works out your latitude and longitude from
  the grid. On AR-Cluster and DXSpider, Show my station on Cluster Log shows
  what the node has.
- **Save on Settings > This app reconnects only when it has to**: a new login,
  password or server. A new Name or QTH is saved and sent to the node you're
  on straight away.
- On AR-Cluster, DXSpider and GoCluster, the note at the top of Cluster Log is
  one line now; Commands to try opens the examples.
- WCY on the WWV tab works on DXSpider nodes (they want `sh/wcy 5`).
- **cluster.log is just the conversation now**: commands, replies and node
  messages. The spots go in **spots.log** beside it, so the commands no longer
  get lost among thousands of spots.

## 0.9.30

- **A Linux version** (a test version for now): each release has a
  `-linux-x64.tar.gz` beside the Windows zip. Voice alerts use espeak-ng; see
  "Is there a Linux version?" in the FAQ.

## 0.9.29

- **Your own startup commands for DXSpider and AR-Cluster**, on Settings >
  Cluster node, sent each time LRspots logs in. AR-Cluster starts with
  `set announce output off` and `set beacon output off`. Write `{call}` for
  your login call and SSID.
- **GoCluster (N2WQ-2, cluster.n2wq.com:8300)** in the server list. LRspots
  sends it `SET/VE7CC` at login so spots arrive with grids, and Settings >
  Cluster node shows GoCluster's own filter commands. It sends a lot of
  skimmer spots: its filter recipes show how to cut them down.

## 0.9.28

- **DXSpider and AR-Cluster servers in the list**, beside CC Cluster, with a
  **Server type** pick in Settings to show just one kind. Spots, alarms and
  everything else in LRspots work on them. Cluster node settings are still for
  CC Cluster: on the others you get a note with that software's own commands
  and manual, and LRspots no longer sends them CC Cluster's commands.
- **Show Paper Only** on the VUCC and FFMA tabs: just the grids confirmed by a
  paper card, instead of scrolling the whole list.
- Behind the scenes: the Windows build now uses the current versions of
  GitHub's build tools.

## 0.9.27

- **New confirmations on every award tab.** DXCC, FFMA and VUCC now have the
  button Challenge has: what your LoTW syncs newly confirmed for that award,
  with the call and date. **Show all** lists them for every award.

## 0.9.26

- **Phone alerts by Telegram.** Free, on Android and iPhone, through your
  own Telegram bot. Settings > Notifications walks you through it: make a bot
  with BotFather, press Start, then Find my chat ID. ntfy is still there too.
- **CQ DX Marathon** on the DXCC tab: a Marathon column with a ✓ for each
  country worked this year, plus your zones and score. Ready for 2027 on
  January 1.
- **Phone box on the Watch list**: tick it for the calls you want sent to
  your phone, alongside Voice and History.
- WhatsApp is off the Notifications page for now: CallMeBot isn't taking new
  numbers. It comes back when it does.

## 0.9.25

- **Alerts on your phone.** New in Settings > Notifications: send ATNO and
  other alerts to the free ntfy app (Android and iPhone), or to WhatsApp
  through CallMeBot when it has room for new numbers. Pick which alerts go,
  and tick **Send to phone** on any alarm. A busy DXpedition
  won't flood you: the same call on the same band goes once per 30 minutes.
- **New confirmations.** After a LoTW sync, see exactly what it confirmed:
  the call, the date and what it filled (a new DXCC, a Challenge slot, a
  mode, a grid). In the sync window, the Cluster Log, and **New
  confirmations** on the Challenge tab.
- **Your LoTW files**: every confirmation in one ADIF file, plus each
  download as LoTW sent it (Settings > Data > Open LoTW files folder).
- **This What's new page** shows once after each upgrade. See it again any
  time on the Help tab.

## 0.9.24

- **Your files now live in a userdata folder** beside lrspots.exe, apart
  from the program's own files. Nothing to do: they move there by themselves
  on the first start.
- **Copy settings from an earlier version** now brings your spot History too.
- The 599DXA logo is on the Help tab. Proud to be a member.

## 0.9.23

- **N4LR DX Client is now LRspots**, and the program is lrspots.exe.
- New website with screenshots: [www.lrspots.com](https://www.lrspots.com)
- No more "SSB" on 30m: spots above the CW part of the band are digital.

## 0.9.22

- **Drag the Live Spots column edges** to make any column wider or narrower.
  Double-click an edge to put it back.
- Block a skimmer's spots on the Block tab by adding -# to its call, for
  example VU2OY-#.
