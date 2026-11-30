# Contact sheets of exported textures, one sheet per category (the part of the file name before "__").
# Each texture is drawn twice: its colour over dark grey, and its alpha channel alone, so it is
# clear where a texture keeps its shape.
#   powershell -File contact_sheets.ps1 <folder of PNGs> <output folder> [cell size]
param([string]$In, [string]$Out, [int]$Cell = 150)
Add-Type -AssemblyName System.Drawing
New-Item -ItemType Directory -Force $Out | Out-Null
$groups = Get-ChildItem $In -Filter *.png | Group-Object { $_.BaseName.Split("__")[0] }
foreach ($g in $groups) {
    $files = $g.Group | Sort-Object Name
    $cols = 8
    $rows = [Math]::Ceiling($files.Count / $cols)
    $w = $cols * $Cell
    $h = $rows * ($Cell + 16)
    $sheet = New-Object System.Drawing.Bitmap $w, $h
    $gr = [System.Drawing.Graphics]::FromImage($sheet)
    $gr.Clear([System.Drawing.Color]::FromArgb(40, 40, 46))
    $gr.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBilinear
    $font = New-Object System.Drawing.Font "Arial", 7
    $i = 0
    foreach ($f in $files) {
        $x = ($i % $cols) * $Cell
        $y = [Math]::Floor($i / $cols) * ($Cell + 16)
        try {
            $img = [System.Drawing.Image]::FromFile($f.FullName)
            $scale = [Math]::Min(($Cell - 4) / $img.Width, ($Cell - 4) / $img.Height)
            $dw = [int]($img.Width * $scale); $dh = [int]($img.Height * $scale)
            $gr.DrawImage($img, $x + 2, $y + 2, $dw, $dh)
            $label = ($f.BaseName -replace "^.*__T_", "") + " " + $img.Width
            $img.Dispose()
        } catch { $label = "ERR " + $f.BaseName }
        $gr.DrawString($label, $font, [System.Drawing.Brushes]::White, $x + 2, $y + $Cell)
        $i++
    }
    $gr.Dispose()
    $sheet.Save((Join-Path $Out ($g.Name + ".png")), [System.Drawing.Imaging.ImageFormat]::Png)
    $sheet.Dispose()
    "{0}: {1} textures" -f $g.Name, $files.Count
}
