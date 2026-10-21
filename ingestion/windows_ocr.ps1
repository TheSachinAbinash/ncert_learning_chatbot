param(
    [Parameter(Mandatory = $true)][string]$RequestPath,
    [string]$Language = 'en-US'
)

# Local Windows OCR only. No downloads, language installation, or network calls.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]

$taskBridge = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
    $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-WinRtOperation($Operation, [Type]$ResultType) {
    $pendingTask = $taskBridge.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    if (-not $pendingTask.Wait(20000)) { throw 'Windows OCR operation timed out.' }
    return $pendingTask.Result
}

try {
    $request = Get-Content -LiteralPath $RequestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $images = @($request.images)
    if ($images.Count -lt 1 -or $images.Count -gt 96) { throw 'Expected between 1 and 96 images.' }
    $recognizerLanguage = New-Object Windows.Globalization.Language($Language)
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($recognizerLanguage)
    if ($null -eq $engine) { throw "No installed OCR language matching $Language. No language packs were installed." }
    $results = @()
    foreach ($image in $images) {
        $stream = $null
        $bitmap = $null
        try {
            $imagePath = (Resolve-Path -LiteralPath ([string]$image.path)).Path
            if ((Get-Item -LiteralPath $imagePath).Length -gt 8MB) { throw 'Image exceeds 8 MiB limit.' }
            $file = Wait-WinRtOperation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imagePath)) ([Windows.Storage.StorageFile])
            $stream = Wait-WinRtOperation ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
            $decoder = Wait-WinRtOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Wait-WinRtOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            if ($bitmap.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or
                $bitmap.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) { throw 'Image exceeds OCR pixel limit.' }
            $recognized = Wait-WinRtOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $lines = @()
            foreach ($line in $recognized.Lines) {
                $words = @()
                foreach ($word in $line.Words) {
                    $bounds = $word.BoundingRect
                    $words += @{text = $word.Text; bbox = @($bounds.X, $bounds.Y, ($bounds.X + $bounds.Width), ($bounds.Y + $bounds.Height))}
                }
                $lines += @{text = $line.Text; words = $words}
            }
            $results += @{id = [string]$image.id; status = 'recognized_unverified'; text = $recognized.Text;
                          lines = $lines; width = $bitmap.PixelWidth; height = $bitmap.PixelHeight;
                          text_angle_degrees = $recognized.TextAngle; confidence = $null}
        } catch {
            $results += @{id = [string]$image.id; status = 'failed'; error = $_.Exception.Message}
        } finally {
            if ($null -ne $bitmap) { $bitmap.Dispose() }
            if ($null -ne $stream) { $stream.Dispose() }
        }
    }
    @{engine = 'windows.media.ocr'; language = $engine.RecognizerLanguage.LanguageTag;
      max_image_dimension = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension;
      platform_version = [Environment]::OSVersion.Version.ToString(); results = $results} | ConvertTo-Json -Depth 12 -Compress
} catch {
    @{engine = 'windows.media.ocr'; status = 'unavailable'; error = $_.Exception.Message} | ConvertTo-Json -Compress
    exit 2
}
