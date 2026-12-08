' Inicia el radar sin ventana. Copia este archivo como radar_oculto.vbs
' y ponle un acceso directo en shell:startup para que arranque con Windows.
' Usa la carpeta donde está este archivo y el pythonw.exe del PATH;
' si Python no está en el PATH, cambia "pythonw" por la ruta completa a pythonw.exe.
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
sh.CurrentDirectory = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Run "pythonw -m radar.monitor", 0, False
