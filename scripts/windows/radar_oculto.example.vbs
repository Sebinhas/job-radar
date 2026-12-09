' Inicia el radar sin ventana. Copia este archivo como radar_oculto.vbs
' y ponle un acceso directo en shell:startup para que arranque con Windows.
' Puedes dejarlo en scripts/windows/ o en la raíz: busca solo la carpeta del proyecto.
' Usa el pythonw.exe del PATH;
' si Python no está en el PATH, cambia "pythonw" por la ruta completa a pythonw.exe.
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
carpeta = fso.GetParentFolderName(WScript.ScriptFullName)
If Not fso.FolderExists(carpeta & "\radar") Then carpeta = fso.GetParentFolderName(fso.GetParentFolderName(carpeta))
sh.CurrentDirectory = carpeta
sh.Run "pythonw -m radar.monitor", 0, False
