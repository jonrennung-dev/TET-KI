param(
    [Parameter(Mandatory = $true)]
    [string]$Ordner,
    [int64]$Mindestgroesse = 1MB
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $Ordner -PathType Container)) {
    throw "Ordner nicht gefunden: $Ordner"
}

$dateien = Get-ChildItem -LiteralPath $Ordner -File -Recurse |
    Where-Object { $_.Length -ge $Mindestgroesse } |
    Sort-Object Length -Descending

$dateien | Select-Object FullName, Length, LastWriteTime |
    Export-Csv -Path "$Ordner\grosse_dateien.csv" -NoTypeInformation -Encoding UTF8

Write-Output "Gefunden: $($dateien.Count) Dateien"
