# Download counts for the N4LR DX Client releases on GitHub.
#
#   powershell -ExecutionPolicy Bypass -File tools\downloads.ps1
#   powershell -ExecutionPolicy Bypass -File tools\downloads.ps1 -Log
#
# GitHub keeps a download count for each file attached to a release (the
# Windows zip) but doesn't show it on the website, so this asks the API.
# The "Source code (zip / tar.gz)" links are not counted by GitHub.
# Counts include your own and testers' downloads, so read them as downloads,
# not users. No login needed (public repo; GitHub allows 60 lookups an hour).
#
# -Log adds today's totals to tools\downloads-history.csv, so you can see the
# trend over time (GitHub only keeps the current count).

param(
    [string]$Repo = "gmacie/n4lr-dx-client",
    [switch]$Log
)

$ErrorActionPreference = "Stop"
$releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases?per_page=100" `
                              -Headers @{ "User-Agent" = "N4LR-DX-Client-downloads" }

$rows = foreach ($r in $releases) {
    $count = 0
    foreach ($a in $r.assets) { $count += [int]$a.download_count }
    [pscustomobject]@{
        Release   = $r.tag_name
        Date      = ([datetime]$r.published_at).ToString("yyyy-MM-dd")
        Downloads = $count
    }
}

$total = ($rows | Measure-Object Downloads -Sum).Sum
if ($null -eq $total) { $total = 0 }

$rows | Format-Table -AutoSize
"Total downloads: $total  ($($rows.Count) releases)"

if ($Log) {
    $csv = Join-Path $PSScriptRoot "downloads-history.csv"
    $today = Get-Date -Format "yyyy-MM-dd"
    if (-not (Test-Path $csv)) { "Date,Release,Downloads" | Out-File $csv -Encoding utf8 }
    foreach ($row in $rows) { "$today,$($row.Release),$($row.Downloads)" | Out-File $csv -Append -Encoding utf8 }
    "$today,TOTAL,$total" | Out-File $csv -Append -Encoding utf8
    "Logged to $csv"
}
