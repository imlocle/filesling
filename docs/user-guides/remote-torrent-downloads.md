# Remote Torrent Downloads

FileSling can submit magnet links and `.torrent` files to qBittorrent running on
an SSH server. The server receives torrent data directly from peers. FileSling
sends only the torrent job and status requests over its SSH connection.

## Requirements

- A saved FileSling SSH connection to the server running qBittorrent.
- qBittorrent running as a service with its Web UI enabled.
- The qBittorrent Web UI username, password, and port. The usual port is `8080`.
- A server folder that qBittorrent can write to. If Jellyfin should index the
  downloads, the folder must also be in a Jellyfin library.

FileSling connects to `127.0.0.1:<port>` on the SSH server through an SSH direct
channel. It does not connect to the Web UI through the local network. Keep the
qBittorrent Web UI port blocked from the public internet with the server firewall
and router. FileSling's SSH tunnel does not change qBittorrent's listener or
firewall configuration.

## Configure the server

1. Connect to the saved SSH server running qBittorrent.
2. Open **Remote Torrent Downloads** from FileSling's toolbar or File menu.
3. If qBittorrent credentials are missing, FileSling opens the active SSH server's
   settings on the **Server** section's **qBittorrent** tab. This is the same
   complete Settings window opened by the top-right gear. Enter the Web UI port,
   username, and password.
   Leave the port at `8080` if qBittorrent uses its usual default.
4. Optionally enter a default download folder on the server. Leave it blank to
   use qBittorrent's configured default folder.
5. Optionally enable **Remove completed FileSling jobs**. FileSling removes the
   qBittorrent job after it reaches 100% and keeps its downloaded files. This
   stops seeding. The option applies to torrents submitted through FileSling.
6. Choose **Save**. FileSling stores the Web UI password in the operating system
   credential store. To return later, open Settings from the top-right gear and
   select **Server → qBittorrent**. The **Settings** button in Remote Torrent Downloads
   opens that same window directly on the active server's settings. **Manage
   Servers** and **Edit** also open the same complete Settings window for the
   selected server. Saving from the torrent window reloads qBittorrent settings
   and refreshes the job list.

You can manage destination profiles under Settings → **Destinations** and use a
profile to choose a different download folder for a particular library. Opening
Remote Torrent Downloads from the explorer uses the
current folder. Otherwise, a profile for the active server supplies the initial
folder, with the saved qBittorrent folder as the fallback. You can edit the folder
before adding each job.

## Add and manage downloads

1. Open **Remote Torrent Downloads** from the toolbar button or the File menu. If
   you open it from the remote explorer, its current folder is selected by default.
2. Paste a magnet link and choose **Add Magnet**, or choose **Add .torrent File**.
3. Check the server-side download folder, then add the job.
4. Select a job to pause, resume, move, or remove it. To move a torrent, enter
   the destination folder in **Download folder on server** and choose
   **Move Selected**. qBittorrent moves the data and keeps tracking the torrent.
   The folder must exist and be writable by qBittorrent.
5. **Remove Job, Keep Data** removes the job from qBittorrent without deleting
   its downloaded files. **Delete Job + Data** permanently deletes both the job
   and its downloaded files after confirmation.
6. Select a torrent and choose **Files...** to see its files, sizes, and progress.
   Uncheck files to set them to **Do not download**, then apply the selection.
   Magnet links may need time to retrieve metadata before their files appear.
   Data already downloaded for unchecked files may remain on the server.

Local `.torrent` files can be up to 32 MB.

FileSling refreshes the job list every ten seconds while this window is open. If
automatic removal is enabled, completion monitoring continues while FileSling is
running and connected, even after the torrent window is hidden. Completed jobs
already in qBittorrent are removed after FileSling reconnects. Jobs added before
this version are not automatically removed because they do not have FileSling's
management tag.
You can keep entering a magnet link during a refresh. If you submit while a
refresh is already running, FileSling queues the request and sends it when the
refresh finishes. The qBittorrent service continues downloading and seeding if
FileSling closes. Automatic removal pauses until FileSling reconnects.
Opening the window later shows the jobs still known to qBittorrent. To relocate
a torrent, use **Move Selected** so qBittorrent updates its location and keeps
seeding from the new folder.

### Limit uploads to peers

Automatic removal stops seeding after a FileSling-managed torrent completes.
While a torrent is downloading, qBittorrent can still upload pieces it has
received. To cap this traffic, set a global upload speed limit in qBittorrent's
Web UI under its speed settings. The global limit affects every torrent on that
server. qBittorrent also supports per-torrent upload and share-ratio limits.
See the [official WebUI API documentation][qbittorrent-api] for the upload-limit
controls. A value of zero means unlimited in the global upload-limit API.

### A job shows Error

`Error` means qBittorrent stopped the job because of an error. Select **Resume**
to retry it. If it returns to Error, check the qBittorrent Web UI or service logs
for the cause. Also confirm that the selected server folder exists and that the
account running qBittorrent can access and write to it. FileSling's status list
shows qBittorrent's error state, but older qBittorrent API versions may not
provide the underlying error message.

## Jellyfin refresh

When FileSling observes a job reach 100%, it requests a Jellyfin library refresh
if scanning is enabled in the server settings or the active destination profile.
With automatic removal enabled, FileSling can observe completion while the
downloads window is hidden. Configure a Jellyfin URL and API key in the server
settings. Jellyfin must already have a library that includes the download folder.
The refresh requests a library scan; it does not add or change Jellyfin library
paths.

The Jellyfin completion scan depends on FileSling observing the transition to
100%. If FileSling is closed while a job completes, it does not request a delayed
scan when it next opens. Automatic removal is retried after FileSling reconnects.

For qBittorrent 4.5.2 API details, see the
[official WebUI API documentation][qbittorrent-api].

[qbittorrent-api]: https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-4.1%29
