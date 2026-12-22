# ClassSense

ClassSense is a Windows desktop app that helps teachers review attendance after a lecture. It checks classroom photos against the selected roster at intervals, then prepares a compact report. **The teacher verifies the evidence and records attendance in the college ERP.**

## How a lecture works

1. **Prepare the roster.** Add students individually or import an Excel register. Each student is identified by division and roll number.
2. **Start capture.** The default schedule takes a photo every 10 minutes during a 60-minute lecture. If two cameras see the same student at one checkpoint, it counts as one observation.
3. **Review the results.** Check students marked *Review* or *Not detected* against the saved photos. Save your place to return to the same student and camera view later.
4. **Export the report.** The DOCX includes selected classroom photos for verification. The TXT file provides a compact roster.

## Try a simulated lecture

With the Windows app installed, open **Practice-Day-2.cmd**, select **Both live**, then choose **Start lecture**. The five fictional students should produce three present, one for review and one not detected. Try **Camera 2 frozen** and advance the clock to see how the app handles a repeated image.

The simulation uses scripted decisions and a temporary register. It requires no camera or email account. Classroom recognition accuracy remains unverified.

## Run from source on Windows

Install Python with Tk support. From the repository root, run these commands in PowerShell.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\Practice-Day-2.cmd
```

For live recognition, add the [required model files](PROJECT_GUIDE.md#model-files-for-a-fresh-clone) separately, then run `Launch ClassSense.cmd`. Keep student photos, filled registers, reports and camera credentials out of Git.

## Documentation

- [Full project guide](PROJECT_GUIDE.md) covers setup, lecture controls, evidence retention and recovery.
- [Recognition and evaluation](PROJECT_EXPLANATION.md) explains the decision rules and experimental limits.
- [Windows deployment](DEPLOYMENT.md) covers installation and camera diagnostics.
- [30-day development plan](MONTH_PLAN.md) tracks project milestones and testing.
