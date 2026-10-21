param(
    [Parameter(Mandatory = $true)][string]$SourceId,
    [Parameter(Mandatory = $true)][string]$DownloadUrl
)

# The signed URL comes from an authenticated Drive connector response. Never
# persist it in the inventory, report, or error log. Only one original is staged.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
$projectRoot = Split-Path -Parent $PSScriptRoot
$inventory = Get-Content -LiteralPath (Join-Path $projectRoot 'ingestion/samples/drive_inventory.json') -Raw | ConvertFrom-Json
if ($inventory.scope.root_folder_id -ne '12mP9bwsY-3LrpjukuZQkLLxsepkj0EaZ') { throw 'Unexpected inventory root.' }
if ($SourceId -notmatch '^[A-Za-z0-9_-]+$') { throw 'Invalid source identifier.' }
$matchesInScope = @()
foreach ($subject in $inventory.subjects) {
    foreach ($source in $subject.files) {
        if ($source.id -eq $SourceId -and $source.parent_ids -contains $subject.id) { $matchesInScope += $source }
    }
}
if ($matchesInScope.Count -ne 1) { throw 'Source is not uniquely registered in the authorized subtree.' }
$registered = $matchesInScope[0]
if ($registered.mime_type -ne 'application/pdf' -or $registered.size_bytes -gt 16MB) { throw 'Source is outside the PDF experiment budget.' }
$uri = [Uri]$DownloadUrl
if ($uri.Scheme -ne 'https' -or -not $uri.Host.EndsWith('.oaiusercontent.com')) { throw 'Unexpected authenticated file-reference host.' }
$cacheRoot = Join-Path $projectRoot 'tmp/ingestion-ocr/sources'
$null = New-Item -ItemType Directory -Path $cacheRoot -Force
$cacheRoot = (Resolve-Path -LiteralPath $cacheRoot).Path
$destination = Join-Path $cacheRoot ($SourceId + '.pdf')
$partial = $destination + '.partial'
foreach ($target in @($destination, $partial)) {
    if (-not [IO.Path]::GetFullPath($target).StartsWith($cacheRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Cache path escaped its root.' }
}
if (Test-Path -LiteralPath $destination) { throw 'Source already staged; inspect or explicitly clean up the existing file.' }
if (@(Get-ChildItem -LiteralPath $cacheRoot -File -Filter '*.pdf').Count -gt 0) { throw 'Another original is staged; process it before downloading another.' }
if (Test-Path -LiteralPath $partial) { throw 'An interrupted partial file needs explicit cleanup.' }
$client = New-Object System.Net.Http.HttpClient
$client.Timeout = [TimeSpan]::FromSeconds(45)
try {
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        $response = $null
        $inputStream = $null
        $outputStream = $null
        $completed = $false
        try {
            $response = $client.GetAsync($uri, [Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
            $statusCode = [int]$response.StatusCode
            if ($statusCode -ne 200) {
                if ($statusCode -in @(429, 500, 502, 503, 504) -and $attempt -lt 3) {
                    Start-Sleep -Seconds ([Math]::Pow(2, $attempt))
                    continue
                }
                throw "Authenticated download failed with HTTP $statusCode. Refresh an expired file reference; do not change sharing permissions."
            }
            $declaredLength = $response.Content.Headers.ContentLength
            if ($null -ne $declaredLength -and $declaredLength -ne $registered.size_bytes) { throw 'Download size differs from the registered source.' }
            $inputStream = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
            $outputStream = [IO.File]::Open($partial, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
            $buffer = New-Object byte[] 65536
            $totalBytes = 0
            while (($readCount = $inputStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
                $totalBytes += $readCount
                if ($totalBytes -gt 16MB -or $totalBytes -gt $registered.size_bytes) { throw 'Download exceeded its registered byte budget.' }
                $outputStream.Write($buffer, 0, $readCount)
            }
            $outputStream.Dispose()
            $outputStream = $null
            if ($totalBytes -ne $registered.size_bytes) { throw 'Download was truncated.' }
            if ($registered.sha256 -and (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash.ToLowerInvariant() -ne $registered.sha256) { throw 'Download fingerprint differs from the prior source.' }
            Move-Item -LiteralPath $partial -Destination $destination
            $completed = $true
            @{source_id = $SourceId; path = $destination; size_bytes = $totalBytes; attempts = $attempt} | ConvertTo-Json -Compress
            break
        } finally {
            if ($null -ne $outputStream) { $outputStream.Dispose() }
            if ($null -ne $inputStream) { $inputStream.Dispose() }
            if ($null -ne $response) { $response.Dispose() }
            if (-not $completed -and (Test-Path -LiteralPath $partial)) { Remove-Item -LiteralPath $partial }
        }
    }
} finally {
    $client.Dispose()
}
