# ClassSense

ClassSense is a Windows desktop app for reviewing classroom attendance. If a student disputes a result, the teacher can search by roll and division, open the lecture and jump to a numbered face.

The app takes stills at scheduled intervals and compares faces with the selected roster. The teacher checks disputed entries and records the final decision in the college ERP. ClassSense has no ERP write access.

## Run the demo

On Windows x64, open PowerShell in the repository root. The development build uses Python 3.14 with Tk.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\Practice-Day-2.cmd
```

If you already have the Windows build, open `Practice-Day-2.cmd` in the installation folder.

To try the [camera check](PROJECT_GUIDE.md#check-classroom-regions), choose **Dim left seats → Preview cameras → Check framing**. Select A1 or C1 for lighting advice. Press **Resume view** and switch back to **Both live**.

Leave **Both live** selected and click **Start lecture**. The two simulated cameras share one student. Check that the student gets one sighting, then switch to **Camera 2 frozen** and advance ten minutes. The repeated frame should be skipped.

The demo uses five fictional students and scripted matches. It needs no webcam, mail account or model download. For live capture, [install the model files](DEPLOYMENT.md#model-files) and run `Launch ClassSense.cmd`.

## What the teacher gets

| Proposal | What to check |
| --- | --- |
| Present | The matches met the selected rule. A sighting doesn't establish how long the student stayed. |
| Review | A candidate needs another look. Open the numbered face and compare it with the student. |
| Not detected | There was no named candidate. Check camera gaps and the original images before marking anyone absent. |

The Word report includes the whole roster and up to three photos. During the evidence window, the app can also show views left out of the document. Try `=001 @B` to find roll 001 in division B.

## B.Tech project status

We test the workflow with simulated cameras and the matching rules with generated vectors. The image tests include a real detector and recognizer. **We haven't measured classroom accuracy or tested a physical smartboard.**

| If you want to… | Start here |
| --- | --- |
| Set up a class or recover a lecture | [Operator guide](PROJECT_GUIDE.md) |
| Install, troubleshoot or build the Windows package | [Deployment](DEPLOYMENT.md) |
| Read the matching logic and experiment limits | [Recognition design](PROJECT_EXPLANATION.md) |
| Run the regression suite | [Test notes](https://github.com/Vinchuu/Class-Sense/blob/main/REGISTER_TESTS.md) |
| Rehearse a teacher's workflow | [Trial sheet](https://github.com/Vinchuu/Class-Sense/blob/main/TEACHER_TRIAL.md) |
| See what's finished and what's next | [Development plan](MONTH_PLAN.md) |

Keep filled registers, face images, reports, credentials and backups out of Git. The app relies on the Windows account for access to protected records. It has no separate faculty login.

## Historical files

\`docs/archive/attendance_figma_prototype.html\` is an old, untracked wireframe. Its figures and controls are
mock data. The desktop build starts at \`src/main.py\` and has no dependency on the wireframe.
