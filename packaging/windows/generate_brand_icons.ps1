param(
    [string]$Source = (Join-Path $PSScriptRoot '../../src/feedstock/assets/branding/materia-compass.png')
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$brandFolder = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../src/feedstock/assets/branding'))
[void][IO.Directory]::CreateDirectory($brandFolder)
$master = [Drawing.Image]::FromFile([IO.Path]::GetFullPath($Source))
if ($master.Width -ne $master.Height) {
    $master.Dispose()
    throw 'The approved icon master must be square.'
}
$sizes = @(16, 24, 32, 48, 64, 128, 256, 512, 1024)
$pngs = @{}
try {
    foreach ($size in $sizes) {
        # Only size and format conversion: the approved design is not altered.
        $bitmap = [Drawing.Bitmap]::new($size, $size, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $graphics = [Drawing.Graphics]::FromImage($bitmap)
        try {
            $graphics.CompositingQuality = [Drawing.Drawing2D.CompositingQuality]::HighQuality
            $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $graphics.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $graphics.DrawImage($master, [Drawing.Rectangle]::new(0, 0, $size, $size))
            $pngFile = Join-Path $brandFolder "materia-compass-$size.png"
            $bitmap.Save($pngFile, [Drawing.Imaging.ImageFormat]::Png)
            $pngs[$size] = [IO.File]::ReadAllBytes($pngFile)
        } finally {
            $graphics.Dispose()
            $bitmap.Dispose()
        }
    }
} finally {
    $master.Dispose()
}

$icoSizes = @(16, 24, 32, 48, 64, 128, 256)
$ico = [IO.BinaryWriter]::new([IO.File]::Create((Join-Path $brandFolder 'materia-compass.ico')))
try {
    $ico.Write([UInt16]0)
    $ico.Write([UInt16]1)
    $ico.Write([UInt16]$icoSizes.Count)
    $offset = 6 + 16 * $icoSizes.Count
    foreach ($size in $icoSizes) {
        $dimension = if ($size -eq 256) { 0 } else { $size }
        $ico.Write([byte]$dimension)
        $ico.Write([byte]$dimension)
        $ico.Write([byte]0)
        $ico.Write([byte]0)
        $ico.Write([UInt16]1)
        $ico.Write([UInt16]32)
        $ico.Write([UInt32]$pngs[$size].Length)
        $ico.Write([UInt32]$offset)
        $offset += $pngs[$size].Length
    }
    foreach ($size in $icoSizes) { $ico.Write([byte[]]$pngs[$size]) }
} finally { $ico.Dispose() }

function Write-BigEndian([IO.BinaryWriter]$Writer, [UInt32]$Value) {
    $bytes = [BitConverter]::GetBytes($Value)
    if ([BitConverter]::IsLittleEndian) { [Array]::Reverse($bytes) }
    $Writer.Write($bytes)
}
$icnsTypes = @{
    16 = 'icp4'; 32 = 'icp5'; 64 = 'icp6'; 128 = 'ic07'
    256 = 'ic08'; 512 = 'ic09'; 1024 = 'ic10'
}
$icnsSizes = @(16, 32, 64, 128, 256, 512, 1024)
$total = 8
foreach ($size in $icnsSizes) { $total += 8 + $pngs[$size].Length }
$icns = [IO.BinaryWriter]::new([IO.File]::Create((Join-Path $brandFolder 'materia-compass.icns')))
try {
    $icns.Write([Text.Encoding]::ASCII.GetBytes('icns'))
    Write-BigEndian $icns ([UInt32]$total)
    foreach ($size in $icnsSizes) {
        $icns.Write([Text.Encoding]::ASCII.GetBytes($icnsTypes[$size]))
        Write-BigEndian $icns ([UInt32](8 + $pngs[$size].Length))
        $icns.Write([byte[]]$pngs[$size])
    }
} finally { $icns.Dispose() }
Write-Output "Generated PNG, ICO and ICNS display assets in $brandFolder"
