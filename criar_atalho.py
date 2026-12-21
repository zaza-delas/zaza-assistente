# Cria os atalhos "Zaza Assistente" (área de trabalho e menu Iniciar) com o ícone dele. O instalar.bat roda isto.
import os, subprocess
AQUI = os.path.dirname(os.path.abspath(__file__))
ico = os.path.join(AQUI, "ui", "zaza.ico")
pyw = os.path.join(AQUI, "venv", "Scripts", "pythonw.exe")
ui = os.path.join(AQUI, "ui.py")
ps = (
    "$w=New-Object -ComObject WScript.Shell;"
    "foreach($p in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))){"
    " $s=$w.CreateShortcut((Join-Path $p 'Zaza Assistente.lnk'));"
    f" $s.TargetPath='{pyw}'; $s.Arguments='\"{ui}\"'; $s.WorkingDirectory='{AQUI}';"
    f" $s.IconLocation='{ico}'; $s.Description='Zaza Assistente'; $s.Save(); Write-Output ('atalho: '+$s.FullName) }}"
)
subprocess.run(["powershell", "-NoProfile", "-Command", ps])
