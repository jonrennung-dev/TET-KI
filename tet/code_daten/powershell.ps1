param(
    [string]$Name = "Welt"
)

function Get-Begruessung {
    param([string]$Text)
    return "Hallo, $Text!"
}

$werte = 1, 2, 3, 4
Write-Output (Get-Begruessung $Name)
$geradeZahlen = $werte | Where-Object { $_ % 2 -eq 0 }
Write-Output ($geradeZahlen -join ", ")
