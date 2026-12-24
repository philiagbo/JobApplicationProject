# Job Helper

Job Helper finds jobs in the fields you pick, ranks them and fills in applications for you to review. It runs on your own computer and never clicks Submit for you.

## 1. Get Job Helper

Ask the owner to add your GitHub account to this repository.
Install git. Windows: https://git-scm.com/download/win. Mac: open Terminal, type `git --version` and click Install if macOS offers the command line developer tools.
Then, in Command Prompt (Windows) or Terminal (Mac), run this and sign in with your GitHub account if git asks:

    git clone https://github.com/philiagbo/JobApplicationProject.git JobHelper

No git? On the GitHub page click Code, then Download ZIP, and unzip it (see "If you used Download ZIP" below).

## 2. Install Python

Job Helper needs Python 3.9 or newer from https://www.python.org/downloads/.
On Windows, tick "Add python.exe to PATH" on the installer's first screen.
If Python is missing, Start.bat or Start.command opens the download page and says what to do.

## 3. Start

Windows: double-click Start.bat in the JobHelper folder.
Mac: double-click Start.command in the JobHelper folder. A Terminal window opens.
The first start installs what Job Helper needs (a few minutes, needs internet), then Job Helper opens in its own Edge or Chrome window, with a blue toolbar. Applications open there as tabs next to it.
Closed the window? Double-click Start.bat or Start.command again to bring it back. You can also open http://localhost:8765 in any browser on the same computer.
Always start it with Start.bat or Start.command. If a job site or Gmail fails with "CERTIFICATE_VERIFY_FAILED", close Job Helper, run `git pull` in the JobHelper folder and start it again.

## Stop

Close the black window (Windows) or the Terminal window (Mac; click Terminate if asked).

## Update

In the JobHelper folder run `git pull`, then start Job Helper as usual. It installs any new packages by itself.

## Your data

Your jobs, answers and CV stay on your computer in the api/data folder. `git pull` never touches it.

## If you used Download ZIP

Windows: if "Windows protected your PC" appears, click More info, then Run anyway.
Mac: if macOS says Start.command cannot be opened, open System Settings, then Privacy & Security, scroll down and click Open Anyway (on older macOS, right-click Start.command and choose Open).
To update, download the ZIP again and copy your api/data folder into the new folder.
