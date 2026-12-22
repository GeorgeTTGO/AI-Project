$ErrorActionPreference = 'Stop'
$secret = Read-Host 'Paste TeamoRouter API key (hidden), then press Enter' -AsSecureString
$credential = New-Object System.Management.Automation.PSCredential('teamo', $secret)
try {
    $headers = @{Authorization = 'Bearer ' + $credential.GetNetworkCredential().Password.Trim()}
    $catalog = Invoke-RestMethod -Uri 'https://api.teamorouter.com/v1/models' -Headers $headers -MaximumRedirection 0 -TimeoutSec 30
    $ids = @($catalog.data | ForEach-Object { $_.id } | Where-Object { $_ -match '^[a-zA-Z0-9][a-zA-Z0-9._:/-]*$' -and $_ -notmatch '^sk-' } | Sort-Object -Unique)
    if (!$ids.Count) { throw 'No model IDs' }
    $ids | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'catalog.txt')
    Write-Host "Saved $($ids.Count) model IDs to catalog.txt"
} catch {
    Write-Host 'Catalog unavailable. HTTP status:' ([int]$_.Exception.Response.StatusCode)
} finally {
    $headers = $null
    $credential = $null
    $secret.Dispose()
}
