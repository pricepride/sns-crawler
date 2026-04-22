' SNS Crawler — Silent Background Launcher
' 터미널 창 없이 백그라운드로 조용히 실행
Option Explicit

Dim WshShell, strPath, strPython, strScript

strPath   = "d:\Claude\Dev\SNS_Crawler"
strPython = "d:\Claude\.venv\Scripts\python.exe"
strScript = strPath & "\app.py"

Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = strPath

' 0 = 창 없이 실행, False = 기다리지 않음 (백그라운드)
WshShell.Run Chr(34) & strPython & Chr(34) & " " & Chr(34) & strScript & Chr(34), 0, False

Set WshShell = Nothing
