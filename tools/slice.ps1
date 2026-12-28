# Slices each chat screenshot into vertical slices small enough for the vision reader.
param(
    [int]$SliceHeight = 2000,
    [int]$Overlap = 280
)
Add-Type -AssemblyName System.Drawing

$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path (Split-Path -Parent $root) 'Harry'
$out = Join-Path $root 'slices'
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force $out | Out-Null

Get-ChildItem $src -Filter *.png | Sort-Object Name | ForEach-Object {
    $stem = $_.Name -replace '^Screenshot_(\d{8})-(\d{6})_InstaPro2 .*$', '$1-$2'
    $img = [System.Drawing.Image]::FromFile($_.FullName)
    $w = $img.Width
    $h = $img.Height
    $y = 0
    $i = 0
    while ($y -lt $h) {
        $sh = [Math]::Min($SliceHeight, $h - $y)
        $bmp = New-Object System.Drawing.Bitmap($w, $sh)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.DrawImage($img, (New-Object System.Drawing.Rectangle(0, 0, $w, $sh)),
            (New-Object System.Drawing.Rectangle(0, $y, $w, $sh)), [System.Drawing.GraphicsUnit]::Pixel)
        $g.Dispose()
        $i++
        $name = '{0}_s{1:00}.png' -f $stem, $i
        $bmp.Save((Join-Path $out $name), [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
        if ($y + $sh -ge $h) { break }
        $y = $y + $SliceHeight - $Overlap
    }
    $img.Dispose()
}
(Get-ChildItem $out -Filter *.png | Measure-Object).Count
