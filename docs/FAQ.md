# LRspots (the N4LR DX Client): frequently asked questions

The app's website is <https://www.lrspots.com>.

- [Getting started](#getting-started)
  - [How do I install it?](#how-do-i-install-it)
  - [What do I need to run it?](#what-do-i-need-to-run-it)
- [LoTW sync](#lotw-sync)
  - [Why does the first LoTW sync take so long?](#why-does-the-first-lotw-sync-take-so-long)
  - [What does each step download, and what is it used for?](#what-does-each-step-download-and-what-is-it-used-for)
  - [Should I tick "Also download all QSOs"?](#should-i-tick-also-download-all-qsos)
  - [How do I know the sync worked?](#how-do-i-know-the-sync-worked)
  - [Do the FFMA and VUCC switches change the download?](#do-the-ffma-and-vucc-switches-change-the-download)
  - [My sync stopped with "no DXCC credits"](#my-sync-stopped-with-no-dxcc-credits)
  - [What does the W on the DXCC and Challenge tabs mean?](#what-does-the-w-on-the-dxcc-and-challenge-tabs-mean)
  - [How do I keep a history of a call's spots?](#how-do-i-keep-a-history-of-a-calls-spots)
  - [My VUCC or FFMA number doesn't match LoTW](#my-vucc-or-ffma-number-doesnt-match-lotw)
  - [How do I silence the voice alarms for a while?](#how-do-i-silence-the-voice-alarms-for-a-while)
  - [Can alerts come to my phone?](#can-alerts-come-to-my-phone)
  - [Where are the files downloaded from LoTW?](#where-are-the-files-downloaded-from-lotw)
  - [What did my last LoTW sync confirm?](#what-did-my-last-lotw-sync-confirm)
  - [How is my CQ DX Marathon score counted?](#how-is-my-cq-dx-marathon-score-counted)
- [Upgrading and your settings](#upgrading-and-your-settings)
  - [How do I install a new version without losing my settings?](#how-do-i-install-a-new-version-without-losing-my-settings)
  - [How do I back up my settings?](#how-do-i-back-up-my-settings)
  - [Where are my files?](#where-are-my-files)
  - [Where are my passwords kept?](#where-are-my-passwords-kept)
- [Using the app](#using-the-app)
  - [What do "(local)" and "(server)" mean?](#what-do-local-and-server-mean)
  - [How do I change which bands my cluster node sends me?](#how-do-i-change-which-bands-my-cluster-node-sends-me)
  - [How do I send a spot?](#how-do-i-send-a-spot)
  - [How long are spots kept on Live Spots?](#how-long-are-spots-kept-on-live-spots)
  - [How do the colours on Live Spots work?](#how-do-the-colours-on-live-spots-work)
  - [What's the difference between the Alarms tab and the Alerts column?](#whats-the-difference-between-the-alarms-tab-and-the-alerts-column)
  - [How do I make a Live Spots column wider or narrower?](#how-do-i-make-a-live-spots-column-wider-or-narrower)
  - [What is "Needed for me" in an alarm?](#what-is-needed-for-me-in-an-alarm)
  - [The cluster sysop wants to see what my app sent and received](#the-cluster-sysop-wants-to-see-what-my-app-sent-and-received)
  - [Windows says "Windows protected your PC"](#windows-says-windows-protected-your-pc)
  - [Where does the cluster server list come from?](#where-does-the-cluster-server-list-come-from)
  - [Can I use a DXSpider or AR-Cluster server?](#can-i-use-a-dxspider-or-ar-cluster-server)
  - [CTY.DAT won't update when I'm on a VPN](#ctydat-wont-update-when-im-on-a-vpn)

---

## Getting started

### How do I install it?

1. Download `LRspots-...-windows.zip` from the
   [Releases](https://github.com/gmacie/n4lr-dx-client/releases) page.
2. **Right-click the zip and choose Extract All...** Pick a folder of your own,
   such as `C:\Ham\LRspots` (not inside `C:\Program Files`), and click
   **Extract**.
3. Open that folder and run **`lrspots.exe`** (`n4lr-dx-client.exe` in 0.9.22
   and earlier). Beside it you should see
   a lot of `.dll` files and the folders `data`, `DLLs`, `Lib` and
   `site-packages`: the app needs all of them.
4. If Windows says "Windows protected your PC", click **More info**, then
   **Run anyway** (see below).

**Don't run it from inside the zip.** Windows shows a zip like a folder, but
double-clicking the `.exe` there copies only that one file to a temporary folder,
without the files it needs. You then get an error that the
**battery_plus plugin** (and other plugins) **is missing**. Extract the whole zip
and run it from there. If the `.dll` files are missing even after extracting,
your antivirus may have quarantined them: check its quarantine list.

### What do I need to run it?

- **Windows 10 or 11, 64-bit.** Windows 7 and 8 aren't supported by the
  framework the app is built with (Flutter). A Windows 11 laptop with an Arm
  processor (for example Snapdragon) should run it through Windows' built-in
  emulation, but that hasn't been tested.
- **Nothing to install.** Python and everything else the app needs are inside
  the zip. Unzip it (see below) and run the `.exe`.
- **Disk:** the download is about 40 MB. Your own data is small: the LoTW log is
  under 1 MB even for a 76,000-QSO log, and the cluster and spot logs are capped
  at about 20 MB each.
- **Screen:** laid out for 1366 × 768 or larger. Smaller screens work, but more
  things scroll.
- **Network:** the cluster connection (telnet, usually port 7300 or 7373,
  depending on the node), plus normal web (HTTPS) access for LoTW, CTY.DAT, the
  LoTW user list, solar data and the update check. A firewall that blocks
  unusual ports can block the cluster.
- **Built into Windows, used by the app:** Windows Credential Manager (keeps
  your LoTW and cluster passwords) and Windows' own speech voices (for spoken
  alerts; any voice installed in Windows' speech settings works).

### Is there a Linux version?

Yes, from 0.9.30, as a test version: it's built the same way as the Windows
one but hasn't had much use yet. Each release has a
`LRspots-...-linux-x64.tar.gz` beside the Windows zip. It's for 64-bit Intel or
AMD PCs running Ubuntu 22.04, Linux Mint 21, Debian 12 or newer.

1. Unpack it in a folder of your own, for example
   `tar -xzf LRspots-v0.9.30-beta.1-linux-x64.tar.gz -C ~/Ham`.
2. Run `~/Ham/LRspots/lrspots`. Keep the `lib`, `data` and `app` folders
   beside it. Your settings go in `userdata` in the same folder, as on Windows.
3. **Voice alerts** need a speech program:
   `sudo apt install espeak-ng` (or speech-dispatcher, which many desktops
   already have).
4. **Passwords** are kept in your desktop's keyring (GNOME Keyring or KWallet).
   Without one, the app asks for them each time.

If it won't start, run it from a terminal and send the error to
[Issues](https://github.com/gmacie/n4lr-dx-client/issues). On a very minimal
system you may need `sudo apt install libgtk-3-0`.

---

## LoTW sync

### Why does the first LoTW sync take so long?

Almost all of the time is LoTW building your report on its own servers. The app
only starts receiving it once it's ready, and then takes a couple of seconds to
process it.

As an example, here is a first (full) sync of a log with 76,000 QSOs and 54,000
LoTW confirmations:

| Step | Took | Size |
|---|---|---|
| 1. DXCC credits | 6 seconds | 1.3 MB |
| 2. Confirmations | 1 hour 18 minutes | 35 MB |
| 3. All QSOs (optional, off by default) | 1 hour 33 minutes | 49 MB |

You only wait like this once. Later syncs ask LoTW only for what's new since the
last one, which usually takes minutes.

You can close the LoTW window while it runs. The sync carries on, and a small
"LoTW" marker with a spinning circle shows in the bar at the top of the window.
Hover over it to see progress, or click it to open the LoTW window again.

### What does each step download, and what is it used for?

1. **DXCC credits.** ARRL's record of your DXCC credits, including paper cards
   (LoTW's DXCC award page). The DXCC counts and the Challenge tab come mainly
   from this.
2. **Confirmations.** Every QSO confirmed on LoTW, with grid squares. It adds
   confirmations not yet applied to your DXCC record, and it's the only source
   of grid squares, so the **FFMA** and **VUCC** tabs depend on it.
3. **All QSOs** (only if you tick it). Every QSO you've uploaded, confirmed or
   not.

The app combines them into `logbook.json` and saves it after each step, so a
sync that's stopped part way keeps what it already has. Sync again, and it
carries on from there.

### Should I tick "Also download all QSOs"?

Usually not. The only thing it adds is telling a **"New DXCC (never worked)"**
spot apart from an **"Unconfirmed DXCC"** one. Without it, an entity you've
worked but never confirmed counts as never worked.

For the 76,000-QSO log above, the all-QSOs step took an hour and a half and
changed the saved log by 17 bytes. Tick it if that distinction matters to you;
the app remembers your choice.

### How do I know the sync worked?

- The LoTW window ends with **"Done: …"**, followed by your DXCC, Challenge and
  FFMA totals.
- In the app's folder, `userdata\logbook.json` gets a new "date modified" after each
  step.
- `userdata\app.log` has a line for each step (for example "added 54416
  confirmations" and "qsls step done and saved"), the final result, and any
  error.

### Do the FFMA and VUCC switches change the download?

No. They only show or hide those tabs and their highlights. The download is the same
either way.

### My sync stopped with "no DXCC credits"

Fixed in 0.9.7. That happened to anyone with no DXCC award account on LoTW. The
sync now carries on and uses your LoTW confirmations for the counts.

### How do I silence the voice alarms for a while?

Click **Voice on**, above the colour chips on Live Spots. It turns red and says
**Voice muted**. Speech stops at once, including anything waiting to be said,
and no alarm speaks until you click it again. Spots are still highlighted, and
**History** still saves them.

Mute lasts until you click it again or restart the app, so you can't forget
it's on. The **Test** buttons on the Watch and Alarms tabs still speak while
muted.

### Can alerts come to my phone?

Yes, by Telegram or ntfy: **Settings > Notifications**. LRspots has to be
running and connected to the cluster for anything to be sent.

- **Telegram:** free, Android and iPhone, through your own Telegram bot (it
  only talks to you). You need a Telegram account.
  1. In Telegram, open **BotFather** (the Notifications page has a link), send
     `/newbot`, and pick a name and a username ending in "bot". BotFather
     replies with your bot's token, a long code like `123456789:AAE...`.
     Paste it into LRspots. Keep it private: anyone with it can use your bot.
  2. Open your new bot (BotFather sends its link) and press **Start**.
  3. In LRspots, press **Find my chat ID**, then **Send test**, then **Save**.
- **ntfy:** free, no account at all, Android and iPhone. Install the ntfy app,
  then click **Make one up** for a topic and subscribe to the same topic in
  the app. Anyone who knows the topic can read it, so keep it hard to guess.

Use **Send test** to check each one, then **Save**.

What goes out: the built-in alerts you tick there (ATNO and ATNO MODE to start
with; also Challenge, Watch, FFMA, VUCC), any alarm with **Send to phone**
ticked on the Alarms tab, and Watch list calls with **Phone** ticked on the
Watch tab. (Ticking Watch in Settings sends every Watch list call; to send only
some, leave it off and tick Phone on those calls.) A message says what it is and the spot, for example
"ATNO CW: 3Y0J" and "14025.0 20m CW Bouvet I. de W3LPL UP 2". The same call on
the same band goes at most once in the repeat time (30 minutes to start with),
so a busy DXpedition doesn't flood your phone.

Your bot token, chat ID and topic are kept in `settings.json`, so they are in
your backups too.

WhatsApp (through the free CallMeBot service) was in 0.9.25. It's off the page
for now because CallMeBot isn't taking new numbers, and it comes back when it
does. Email and text messages (SMS) aren't offered: the US carriers' free
email-to-text gateways have shut down.

### Where are the files downloaded from LoTW?

In the `lotw` folder inside `userdata` (**Settings > Data > Open LoTW files
folder**):

- `lotw-confirmations.adi`: every LoTW confirmation, in one ADIF file you can
  open in your logger. Each sync adds what's new. It starts with the first sync
  in 0.9.25, so it holds only what's new since then until you do one sync with
  **Full download** ticked (slow for a big log), which fills it with all of them.
- `downloads\`: each download as LoTW sent it, the latest 10 of each kind
  (confirmations, DXCC credits, and all QSOs if you download those).

Your DXCC award record is `userdata\dxcc_credits.adi`, as before.

### What did my last LoTW sync confirm?

The sync window's Done line lists them. They're also in the Cluster Log and
`app.log`, one line each, for example "LoTW new: YA0A (Afghanistan) 17m CW,
worked 2025-11-03: Challenge 17m". **New confirmations** on the Challenge, DXCC,
FFMA and VUCC tabs shows that award's list from every sync, newest first: the
call, entity, band, mode, date worked, and what it filled (a new DXCC entity, a
Challenge slot, a DXCC mode, a VUCC or FFMA grid). **Show all** there, or
**New confirmations** in Settings > Data, lists them for every award. Your first sync in 0.9.25
starts the list.

### How is my CQ DX Marathon score counted?

It has its own **Marathon** tab (turn it on in Settings > This app > Award
tabs). Its **This year** column has a plain ✓ for each country worked this year
(the Marathon doesn't need confirmations) and is blank for the ones still to
work; **Needed only** lists just those. At the top are the countries, CQ zones
(1 to 40, the ones worked in green) and the score. Its arrows show earlier years.
With the tab on, spots of a country or zone you haven't worked this year are
highlighted in teal (**Marathon** in the colour key).

The **Marathon Challenge** switch on that tab adds the Challenge: the same
countries and zones counted again on each of 80, 40, 30, 20, 17, 15, 12 and
10 m, added up. It adds a column per band, a zone row per band and the
Challenge score, and highlights spots of a country or zone new on that band in
light green.
Like the Marathon rules, a country or zone counts once per calendar year (UTC),
on any mode, on 160 through 6 meters (60m and the WARC bands included; 2m and
up don't count), and worked is enough: no QSL needed.

It's counted from your LoTW QSOs and your ADIF imports. LoTW only sends your
unconfirmed QSOs if **Also download all QSOs** is ticked in Sync LoTW, so tick
that (or import your logger's ADIF in Settings > Data) to count them. LoTW has
no CQ zone for an unconfirmed QSO, so LRspots takes it from CTY.DAT for the
call. That can be wrong for a station in a multi-zone country (USA, Canada,
Russia, Australia...) operating away from the zone its prefix suggests.

Only DXCC entities count. The CQ countries list has five more (GM/Shetland,
IT9 Sicily, TA1 European Turkey, 4U1VIC, JW/Bear Island) that aren't counted
here yet. So your score here can be a few short of what you'd submit.

If your count is lower than Club Log's, the missing QSOs are usually ones that
aren't confirmed: LRspots only has them with **Also download all QSOs** ticked
(with **Full download** once, to fetch the older ones), or from an ADIF import
of your log.

### My VUCC or FFMA number doesn't match LoTW

Use **Compare with LoTW...** on the VUCC or FFMA tab. On LoTW, open **Awards**,
then the award account, and the page that lists your grids. Select it all
(Ctrl+A), copy (Ctrl+C), paste it into the box and press **Compare**. You get:

- how many grids are on both,
- **Only in LRspots**: each with the call and date, and whether it's a LoTW QSL
  or a paper card from your ADIF import,
- **Only in LoTW's list**.

Usual reasons for a difference: a paper card (counted here, not on LoTW until
it's credited), a new LoTW confirmation that LoTW hasn't credited yet, or a QSO
made from a grid outside this award account.

### How do I keep a history of a call's spots?

Tick **History** on the call's line in the **Watch** tab, or **Save its spots
to history** in an alarm. From then on, every spot of that call is saved: the
time (UTC), frequency, band, mode, spotter, comment, entity, and what caught it.

- Each call gets its own CSV file, in the `history\watch` or `history\alarm`
  folder inside the app's `userdata` folder. For example, `3Y0J.csv`. A call with a
  / in it is saved with an _ (`VP2V/K1ABC` becomes `VP2V_K1ABC.csv`). An alarm
  file has every call that alarm catches, each in its own file, and its Alarm
  column says which alarm it was.
- Every spot is kept, also repeats from different spotters, so you can see who
  heard it and when.
- The **History** tab shows the files, newest spot first, and a file's spots.
  Click a column heading to sort by it (date, band, mode, frequency, spotter
  and so on); click it again to turn the order round. The red **×** at the end of a
  line deletes just that spot.
  **Delete this file** removes it; nothing is deleted on its own. **Open
  folder** shows the files, which open in Excel.
- Untick History to stop saving; the file stays until you delete it.

### What does the W on the DXCC and Challenge tabs mean?

| Mark | Means |
|---|---|
| ✓ | Confirmed by LoTW or your DXCC record |
| ✓* | Confirmed by a paper card, from your ADIF import (not LoTW) |
| W | Worked, not confirmed (from your ADIF import) |
| ✗ | Needed |

The key is also at the top of the DXCC and Challenge tabs.

The W marks come from your own logger. Export an ADIF file from it (N1MM, Log4OM,
DXKeeper and so on), then go to **Settings > Data > Import ADIF...**, pick the file
(or paste its path) and press **Import**.

- Every QSO in the file counts as worked.
- A QSO whose **QSL_RCVD** field is **Y** (or V) has a paper card, so it counts
  as confirmed: the tabs show ✓* and its spots aren't flagged as needed. If LoTW
  confirms the same entity, band or mode too, it's a plain ✓.
- Paper cards count for **grids** too (FFMA and VUCC), from the QSO's
  **GRIDSQUARE** (or **VUCC_GRIDS** for a grid-line QSO). Those grids get a green
  star, and the call and date come from your log. **MY_GRIDSQUARE** decides
  which award account a card counts for; without it, it counts for all.
- The headers say how many confirmations come from paper cards only: entities
  on DXCC, band slots on Challenge, grids on FFMA and VUCC. That's why your
  totals can be a little higher than LoTW's. On FFMA and VUCC, **Show Paper
  Only** lists just those grids.
- The entity comes from the file's DXCC field. If a QSO has none, the app works it
  out from the call using CTY.DAT.
- Importing again adds to what's there; nothing is removed. Re-import whenever
  you like, and the app remembers the last file you used.
- A full LoTW re-download keeps your imported W marks.
- QSOs that can't be used are skipped, and each one is listed with its reason
  in the **Cluster Log** and in `app.log`, for example
  `QSO 212: K1ABC/MM 20260101 20m SSB: DXCC 0: not a DXCC entity`. Common
  reasons are a missing call, DXCC 0 (maritime mobile), or no DXCC field and a
  call CTY.DAT doesn't recognise. The Cluster Log shows the first 300.
- You can't import while a LoTW sync is running. Wait for it to finish.

Don't use the DXCC tab? Turn it off in **Settings > Award tabs**.

---

## Upgrading and your settings

### How do I install a new version without losing my settings?

Unzip the new version into any folder, a new one is fine, and run it. On its
first start it looks for your previous copy in the folders beside it (and, from
0.9.21, in the folder it was unzipped into) and asks:

> **Settings from your previous version** … *Copy my settings* / *Start fresh*

If it finds more than one earlier copy, it lists them all with when each was
last used, and ticks the most recent; pick the one you want. Click **Copy my
settings**. It copies your settings, alarms, watch list, block list and LoTW
log. Your previous copy isn't changed, so you can delete its folder once you're
happy with the new one.

(This works from 0.9.8 on. If an older version asks to copy settings from
`%APPDATA%`, ignore it: those are very old settings.)

**Windows put it in an extra folder?** Windows' **Extract All** adds the zip's
name to the end of the folder you choose, for example
`C:\Ham\LRspots\LRspots-v0.9.23-beta.1-windows`. To unzip straight into
`C:\Ham\LRspots`, delete that last part in the Extract All box before you click
Extract. Either way works; it's just where the files go.

**Windows won't let you delete the old copy's folder** (it asks for
administrator permission, or says the folder is in use)? Something still has a
file open in it. Before 0.9.21, the hidden PowerShell process that speaks the
voice alarms could stay running for a while after the app closed. Close the
app, wait a minute and try again. If it still won't go, open Task Manager, end
any **Windows PowerShell** task under Background processes, then delete the
folder (or just restart Windows). From 0.9.21, the app stops that process when
it closes. A folder under `C:\Program Files` always needs administrator rights:
unzip into a folder of your own instead, such as `C:\Ham\LRspots`.

**It didn't offer to copy your settings?** That happens when the new copy isn't
beside the old one (before 0.9.21, also when it was unzipped inside the old
copy's folder). Use **Settings > Data > Back up now** in the old copy and
**Restore...** in the new one. Or, if the old copy is 0.9.24 or later, copy its
`userdata` folder into the new copy's folder before you start it. Don't copy an
older copy's `data` folder over the new one: that folder also holds files the
program itself needs, and they must come from the same version.

### How do I back up my settings?

**Settings > Data > Back up now** saves your settings, alarms, watch list, block
list and LoTW log in one small zip, in `Documents\N4LR DX Client backups`.

**Restore...** lists your backups, newest first. Click **Choose...** on one, and
you see what's in it, with a count for each part (for example "Block list:
12 entries"). Everything is ticked; untick anything you want to keep as it is
now, then click **Restore**. Before restoring, it backs up what you have now
(marked "made before a restore"). The app then closes; start it again to use
what you restored.

Backups made with older versions (0.9.8 to 0.9.12) can be restored part by part
too.

### Where are my files?

In a `userdata` folder next to the program (`.exe`). Up to 0.9.23 they were in
the `data` folder; the first start of 0.9.24 moves them to `userdata`. The
`data` folder is still there, with the files the program itself needs: leave it
alone.

| File | What it is |
|---|---|
| `settings.json` | Your settings, filters and band colours |
| `alerts.json` | Your alarms (the Alarms tab) and the built-in ones: Challenge, FFMA, VUCC... |
| `watch.json` | Your watch list, and which calls are spoken |
| `blocks.json` | Your block list: calls, spotters, nodes and comment words |
| `logbook.json` | Your LoTW log (credits and confirmations) |
| `dxcc_credits.adi` | The DXCC credits as LoTW sent them |
| `cty.dat`, `lotw-user-activity.csv`, `clusters.json` | Downloaded lists; the app fetches them again if they're missing |
| `app.log` | What the app did, and any errors |
| `cluster.log` (and `.1`, `.2`, `.3`) | Commands sent to the cluster, its replies and messages: at most four files of about 5 MB each |
| `spots.log` (and `.1`, `.2`, `.3`) | Every spot the cluster sent, with UTC times: at most four files of about 5 MB each |
| `history\watch`, `history\alarm` | Spot history: one CSV file per call you track (the History tab). Not in backups |

Before 0.9.13, the alarms and watch list shared `triggers.json`, and the block
list was inside `settings.json`. The first start of 0.9.13 splits them into the
files above, after saving a backup marked "made before the 0.9.13 update".

`app.so`, `icudtl.dat` and `flutter_assets` in the same folder are part of the
program itself (the Flutter runtime), not your data. Your files will move to a
folder of their own called `userdata` in a later version
([issue #6](https://github.com/gmacie/n4lr-dx-client/issues/6)).

### Where are my passwords kept?

Your LoTW and cluster passwords are in **Windows Credential Manager**, not in a
file. So they aren't in backups. On the same PC a restore keeps them; on a new
PC you type them in once.

---

## Using the app

### What do "(local)" and "(server)" mean?

- **(local)**, in yellow: a filter in this app only, for example the band tick
  boxes, the search box or Highlighted only. The cluster still sends every spot;
  the app just hides some.
- **(server)**, in red: something sent to the cluster node, for example a cluster
  command typed by Send. The node's filters decide what it sends you at all.
  **Cluster Log > Show my filters** shows what the node has stored for you.

### How do I send a spot?

On Live Spots, fill in the **Spot** row near the top: the frequency in kHz (for
example `14025` or `7074.5`), the DX call, and an optional comment (up to 30
characters), then press **Spot** or Enter. The app sends
`DX 14025.0 K1ABC your comment` to your cluster node, and everyone on the
network sees it. If the frequency or call doesn't look right (for example
`14.025`, which is in MHz), it tells you instead of sending.

Cluster commands are typed in the **Command** box at the bottom of Live Spots
(and of the Cluster Log).

### How long are spots kept on Live Spots?

**20 minutes** by default. Change it in **Settings > Spot table > Keep spots
for** (5 minutes to 2 hours).

- Spots are kept in memory only. They're cleared when you close the app or
  change the server, login or password on Settings (Save then reconnects).
- The search box and the band tick boxes look through **every** kept spot, so
  unticking a band and ticking it again brings its spots back, and searching
  for a call spotted 15 minutes ago finds it.
- The table shows up to the newest 200 spots that pass your filters.
- Highlighted spots (Watch, Challenge needs, your alarms) are also pinned at the top
  for as long as spots are kept (the same "Keep spots for" time), so newer
  spots don't push them out of sight.

With skimmer (RBN) spots on, a busy node can send a few hundred spots a minute,
so a longer time keeps a lot of spots; that's fine, the app handles it.

### How do I change which bands my cluster node sends me?

**Settings > Cluster node (server) > Bands.** It works like VE7CC's Bands tab:

- **Ask** reads your node's band settings and ticks the boxes to match (it
  sends `SH/FILTER DXBM`).
- Tick the slots you want, untick the ones you don't, then press **Tell** to
  send them to the node (`SET/FILTER DXBM/OFF`, then
  `SET/FILTER DXBM/REJECT` with the unticked slots).

Each slot is a part of a band (CW, Digital, Phone, FM), by frequency rather than
by the mode the spotter typed. Unticked slots are never sent to you, which also
cuts the traffic. The setting is kept on the node, so it applies to any program
you use with that login.

Beside it, **Time filter** limits a band to certain hours (UTC): for example
160m only from 2200 to 1230. **Ask** reads it from the node
(`SH/FILTER BANDTIME`); **Tell** sends it (`SET/FILTER BANDTIME/OFF`, then
`SET/FILTER/160 BANDTIME/PASS 2200,1230` for each band with times). Leave a
band's Start and Stop blank and its spots come all day. The app reads both
settings from the node a few seconds after logging in.

The band tick boxes on Live Spots are different: they only hide spots in this
app and don't change what the node sends.

### How do the colours on Live Spots work?

- **Band colours:** each band's spots can have their own text colour, set in
  **Settings > Appearance > Band colours**. Normal is the theme's ordinary text
  colour.
- **Highlight colours:** a spot that's on your Watch list, fills a Challenge
  slot, or matches one of your alarms gets that colour on its **DX call** and
  in its **Alerts** column, which names what matched (for example "Watch",
  "Challenge" or the alarm's name). The rest of the row keeps its band colour.
  An alarm set to bold makes the whole row bold. The built-in colours are
  **yellow** for Watch, **red** for ATNO, **orange** for Challenge, **cyan** for
  FFMA and **blue** for VUCC.
- **Red (DXCC):** **ATNO** is an entity you haven't confirmed on any band or
  mode (by LoTW or a paper card). **ATNO CW**, **ATNO SSB** or **ATNO DIGI** is one you
  still need confirmed on the spot's mode. Either one shows instead of
  "Challenge". **- W** after it (for example "ATNO - W" or "ATNO CW - W") means you've worked it but it isn't confirmed yet; that
  comes from your [ADIF import](#what-does-the-w-on-the-dxcc-and-challenge-tabs-mean).
  Turning the DXCC tab off in **Settings > Award tabs** turns these off too.

### How do I make a Live Spots column wider or narrower?

Drag the thin bar at the right end of the column's heading. The heading moves
as you drag, and the rows follow when you let go. The width is saved.
Double-click the bar to put that column back to its usual width. **Comment**
has no bar: it takes whatever room is left.

Which columns are shown, and in what order, is set under **Settings >
This app (local) > Spot table**.

### What's the difference between the Alarms tab and the Alerts column?

The **Alarms** tab is where you make your own rules ("VP8* on 20m", "new band
DXCC on 160m CW"...). The **Alerts** column on Live Spots names everything a
spot matched: your Watch list, Challenge, FFMA, VUCC, and any of your alarms.
(Before 0.9.14 the tab was also called Alerts.)

### What is "Needed for me" in an alarm?

The **Needed for me** ticks make an alarm match only the spots you still need,
from your LoTW log (and your ADIF import):

- **New DXCC (never worked):** an entity you've never worked
- **Unconfirmed DXCC:** worked, but not confirmed
- **New band DXCC:** an entity you still need on the spot's band
- **New mode DXCC:** an entity you still need on the spot's mode (CW, SSB or digital)

The built-in highlights already show these for every spot: the first two are
**ATNO** and **ATNO - W**, the third is **Challenge**, and the fourth is
**ATNO CW / SSB / DIGI**. So if all you want is to see needed spots, you don't
need these ticks.

They're for combining "needed" with an alarm's other settings and actions. For
example, "New band DXCC, 160m, CW, spotted from NA, speak it". The built-in
highlights never speak and don't save to History. Without the tick, a 160m CW
alarm speaks for every 160m CW spot; with it, only for the ones you still need.

Leave them all unticked and the alarm doesn't care whether you need the station.

### The cluster sysop wants to see what my app sent and received

The commands LRspots sent, the node's replies and messages, and connect and
disconnect notes are saved in `userdata\cluster.log`, each with a UTC time. The
spots themselves go in `spots.log` beside it, so the commands don't get lost
among thousands of spots. **Cluster Log > Open folder** takes you there. Your
cluster password is never written; it shows as "(password)".

### Windows says "Windows protected your PC"

The app isn't code-signed, so Windows shows this the first time. Click
**More info**, then **Run anyway**.

### CTY.DAT won't update when I'm on a VPN

CTY.DAT (AD1C's country file, which tells the app which entity a call is in)
comes from country-files.com. Behind some VPNs the site sends a "check you're
human" web page instead of the file. The app spots that and keeps your current
copy, so nothing breaks; you just don't get the new version. CTY.DAT changes
about once a month, so this is rarely urgent.

Either:

- turn the VPN off for a moment and press **Settings > Data > Get latest CTY.DAT**, or
- with the VPN on, open <https://www.country-files.com/cty/cty.dat> in your
  browser (it can usually get past the check) and save the file. Then press
  **Load from file...** next to Get latest CTY.DAT, pick the file (it starts in
  your Downloads folder) and press **Load**.

The app checks a loaded file the same way as a download: a web page or a broken
file is refused and your current copy stays.

### Where does the cluster server list come from?

From [dxcluster.info](https://dxcluster.info/telnet/DXCLUSTER.htm): the CC
Cluster, DXSpider and AR-Cluster nodes that passed their last check, each
marked with its software. **Server type** in Settings shows just one kind. That site now asks browsers to wait
a moment before showing the list, which the app can't do, so the app downloads
a copy of the list kept on the app's GitHub page instead, once a week. Settings
shows the date of the list.

### Can I use a DXSpider or AR-Cluster server?

Yes. Pick one in Settings (or type its host and port) and press **Save and
reconnect**. Spots, alarms, the Watch and Block lists, history, LoTW, the award
tabs and phone alerts all work the same, and the status line shows which kind
of server you're on, e.g. "Connected to ws7i.ewarg.org as N4LR-22 (AR-Cluster)".

What's still CC Cluster only, for now: **Settings > Cluster node** (band/mode,
band times, skimmer), the quick buttons on the Cluster Log, and the command list
behind the **?** next to Send. On DXSpider and AR-Cluster those show a note
instead, with links to that software's manual and a few of its commands. Its
filters and settings are set with its own commands in the Command box. LRspots
doesn't send CC Cluster's own commands (set/ve7cc, SH/FILTER DXBM) to them.

Spots from a CC Cluster node carry the DX station's grid and the node they came
through; on other servers the Grid column fills only when the spot's comment has
a grid, and the Block list's node entries have nothing to match.
