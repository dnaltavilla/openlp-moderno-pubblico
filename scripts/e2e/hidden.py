# flake8: noqa
"""hidden.py <output file> <script> [arguments]: run one of these scripts with the real windows of Windows, on a desktop which nobody sees"""
import os, sys, win32con, win32event, win32process, win32service
name = f'OpenLPe2e{os.getpid()}'; desktop = win32service.CreateDesktop(name, 0, win32con.GENERIC_ALL, None)
info = win32process.STARTUPINFO(); info.lpDesktop = name; os.environ['E2E_QPA'] = 'windows'; os.environ['PYTHONIOENCODING'] = 'utf-8'
line = ' '.join(f'"{part}"' for part in [sys.executable, *sys.argv[2:]])
process, *_ = win32process.CreateProcess(None, f'cmd /c "{line} > "{os.path.abspath(sys.argv[1])}" 2>&1"', None, None, False, win32con.CREATE_NO_WINDOW, None, None, info)
if win32event.WaitForSingleObject(process, 110000) != win32event.WAIT_OBJECT_0: print('too long'); win32process.TerminateProcess(process, 1)
print('exit', win32process.GetExitCodeProcess(process))
