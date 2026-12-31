"""The text of Shine Up's Help center, in English and Turkish.

Each section has an id, a title, a one-line summary and blocks:
  ("p", text)            a paragraph          ("h", text)      a sub-heading
  ("steps", [text...])   numbered steps       ("list", [...])  bullet points
  ("keys", [(keys, what)...])  a shortcut table
  ("tip", text)          a highlighted tip    ("warn", text)   a highlighted warning
Text may use <b> and <i>. Languages other than these two show the English text.
"""
from app.cloud_live import OPEN as LIVE_CLOUD

EN = [
    {"id": "start", "title": "Getting started", "summary": "What Shine Up does and how to make your first presentation.",
     "blocks": [
         ("p", "Shine Up is a presentation app for Windows. You design slides, then present them on a second screen "
               "(a projector, TV or monitor) while you keep the controls, the next slide and your timers on your own screen."),
         ("h", "The main areas"),
         ("list", [
             "<b>Home</b> (Ctrl+1): your recent presentations, and buttons to create, open or import one.",
             "<b>All slides</b> (Ctrl+2): every saved presentation, with search, pinning and the recycle bin.",
             "<b>Launch Slide</b> (Ctrl+3): Live Control, where you present.",
             "<b>Logo menu</b>: click the Shine Up logo in the middle of the bar below for every command, settings, help and updates.",
         ]),
         ("h", "Make your first presentation"),
         ("steps", [
             "Press <b>Ctrl+N</b> (or <b>Create presentation</b> on Home).",
             "Choose <b>Blank</b>, pick a ready-made <b>template</b>, or <b>import</b> a PowerPoint, Google Slides or PDF file.",
             "Edit the slides: click an object to select it, double-click text to type.",
             "Press <b>Ctrl+S</b> and give the presentation a name. Later saves keep the same name.",
             "Press <b>F5</b> to present it, or <b>Shift+F5</b> to start from the open slide.",
         ]),
         ("tip", "Every presentation opens in its own tab, like a web browser. Ctrl+Tab moves to the next tab, "
                 "Ctrl+W closes one and Ctrl+Shift+T reopens the last one you closed."),
     ]},
    {"id": "edit", "title": "Editing slides", "summary": "The editor, selecting, moving, aligning and undoing.",
     "blocks": [
         ("p", "The editor has three parts: the <b>slide list</b> on the left, the <b>canvas</b> in the middle and the "
               "<b>Properties / Layers</b> panel on the right. The <b>insert bar</b> sits right under the canvas."),
         ("h", "Slides"),
         ("list", [
             "Add a blank slide with <b>Ctrl+M</b> or the add button in the slide list.",
             "Click a slide in the list to edit it. Its menu lets you duplicate, delete or skip it in the show.",
             "A skipped slide stays in the file but is not shown while presenting: handy for drafts and spare slides.",
         ]),
         ("h", "All text in one place"),
         ("p", "Press <b>Ctrl+F</b> (or the text button above the slide list) to see every text of the presentation on one page, "
               "beside a small picture of each slide."),
         ("list", [
             "Type in any text: the slide and its picture change with it. <b>Tab</b> goes to the next text.",
             "<b>Find</b> and <b>Replace</b> work on every slide at once, tables and polls included.",
             "<b>Ctrl+Enter</b> moves the text after the cursor to a new slide that otherwise looks the same.",
             "Turn on <b>Speaker notes</b> to write the notes of every slide there too.",
             "Click a slide's picture to open it in the editor. <b>Esc</b> goes back to the slide you worked on.",
         ]),
         ("h", "Presentations written in HTML"),
         ("list", [
             "On a slide it runs while you present: the arrow keys go through its own slides first, <b>Esc</b> leaves.",
             "Select it in the editor and choose <b>Edit code</b> to change it. A PDF or PowerPoint file holds only its picture.",
             "It cannot reach your files. A page from someone else starts only when you press <b>Start</b>.",
         ]),
         ("h", "Editing with friends"),
         ("list", [
             "Open <b>⋯ → Edit together</b> and give your friends the code. They choose <b>Join with a code and edit</b> on Home. Up to ten people can edit one presentation.",
             "All computers must be on the same network, and everybody signed in.",
             "What a friend has in hand carries their name; you can change it once they let go. Undo takes back only your own work.",
             "You can go to Home meanwhile. When the one who shared closes the tab it ends, and the presentation stays with everybody.",
         ]),
         ("h", "Selecting and changing objects"),
         ("list", [
             "Click once to select an object. <b>Ctrl+click</b> adds more objects to the selection.",
             "Drag to move; drag a corner or side handle to resize.",
             "The <b>Properties</b> panel changes colour, outline, size, font, effects and more for the selection.",
             "The <b>Layers</b> panel changes the stacking order and unlocks objects you cannot click on the slide.",
             "<b>Ctrl+G</b> groups the selection, <b>Ctrl+Shift+G</b> ungroups it.",
             "<b>Ctrl+C</b>, <b>Ctrl+V</b> and <b>Ctrl+D</b> copy, paste and duplicate. <b>Delete</b> removes the selection.",
             "Words and pictures copied in another program come onto the slide with <b>Ctrl+V</b>, and so does the link of a YouTube video.",
             "Right-click the slide list and choose <b>Slides from another presentation</b> to bring slides you made before.",
             "<b>Ctrl+Z</b> undoes, <b>Ctrl+Y</b> or <b>Ctrl+Shift+Z</b> redoes.",
         ]),
         ("h", "Precise placement"),
         ("list", [
             "Guides appear while you drag, to line objects up with each other and with the slide's centre and edges.",
             "A readout shows the exact position and size.",
             "Hold <b>Shift</b> while dragging to move along one axis only.",
             "Pictures keep their proportions when resized. Hold <b>Shift</b> to stretch or squash them freely.",
             "Hold <b>Alt</b> while dragging to move freely, without snapping to guides.",
             "The <b>arrow keys</b> nudge the selection.",
         ]),
         ("h", "Zoom and touchpad"),
         ("p", "<b>Ctrl+=</b> and <b>Ctrl+-</b> zoom in and out, <b>Ctrl+0</b> fits the slide again. On a touchpad, pinch to zoom "
               "and move two fingers to pan."),
     ]},
    {"id": "content", "title": "Text, shapes and drawing", "summary": "Typing, shapes, lines, pens and shape effects.",
     "blocks": [
         ("h", "Text"),
         ("list", [
             "Add a text box from the insert bar, or double-click a shape to type inside it.",
             "<b>Enter</b> starts a new line. <b>Esc</b> ends typing and keeps the object selected; Esc again clears the selection.",
             "While you type, Ctrl+Z undoes your typing; outside the text it undoes whole edits.",
             "Font, size, colour, bold, italic and alignment are in the Properties panel.",
             "<b>x²</b> and <b>x₂</b> beside them raise or lower the marked letters, or what you type next. Press again to go back.",
         ]),
         ("h", "Formulas"),
         ("list", [
             "<b>Formula</b> in the insert bar opens a window: type, or press a sign, and fill in the empty boxes. <b>Tab</b> goes to the next one.",
             "Under <b>Handwriting</b>, write the formula with a pen, a finger or the mouse. It is read on your computer and appears in the field above, where you can correct it.",
             "<b>/</b> makes a fraction of what stands before it, <b>^</b> goes up, <b>_</b> goes down, and <b>→</b> comes out again.",
             "Double-click a formula on the slide to change it.",
             "In a poll or contest question the same signs stand above the question, and work in the choices too.",
         ]),
         ("h", "Tables from Excel"),
         ("list", [
             "Copy cells in Excel, click the slide and press <b>Ctrl+V</b>. They become a table you can edit, with their colours and merged cells.",
             "With a cell of a table chosen, Ctrl+V fills the table from that cell on.",
             "Drop an Excel or CSV file on the slide, or use <b>Table › From Excel…</b>. With several sheets or a long list, mark the part you want, or share the list out over several slides.",
             "A table from a file follows it: save the file in Excel and the new numbers come to the slide in a few seconds. Words you typed over a cell stay until that cell changes in Excel. To stop it, choose the table and untick <b>Follow the Excel file</b>. A table you pasted has no file behind it; copy its cells again.",
             "Numbers stand on the right, as in Excel. <b>Alignment</b> in the panel changes the chosen cells, or the whole table.",
         ]),
         ("h", "Shapes and lines"),
         ("p", "<b>Shapes</b> in the insert bar offers rectangles, circles, stars, arrows, speech bubbles and more. "
               "<b>Lines</b> offers straight, elbow and curved lines and arrows. New shapes start grey; change the fill and "
               "outline in the Properties panel."),
         ("h", "Drawing"),
         ("p", "<b>Drawing</b> gives you pens, a pencil, brush, marker, highlighter and an eraser. Draw with a mouse, a pen "
               "or a touch screen; each stroke becomes an object you can move or delete."),
         ("h", "Shape effects"),
         ("p", "Give an object an entrance effect in the Properties panel: <b>Fade</b>, <b>Rise</b>, <b>Grow</b>, "
               "<b>Slide in</b> or <b>Typewriter</b> (text appears letter by letter). Effects play while you present."),
         ("p", "In the <b>Animation</b> drawer, <b>Begins</b> says when an effect starts. With <b>On clicking an object</b> it waits "
               "for a click on that object during the show: click the question and its answer comes in, in any order you like. "
               "A click anywhere else goes on as usual."),
     ]},
    {"id": "media", "title": "Pictures, video and music", "summary": "Adding pictures, GIFs and videos, backgrounds and slide music.",
     "blocks": [
         ("list", [
             "Drag a picture or video file from File Explorer onto a slide, or use the insert bar.",
             "Pictures (PNG, JPG and more), animated GIFs and videos (MP4, MOV, WEBM, MKV, AVI, WMV) are supported.",
             "Click a video to play it, choose when it starts, or trim it in the Properties panel.",
             "<b>Trim video</b>, or a double click on the video: pull the two orange grips to where it should start and end. Only that part plays. The file stays whole, so <b>Whole video</b> brings everything back.",
             "A <b>background picture</b> fills the whole slide, so it should be 16:9 (for example 1920 × 1080). "
             "For other proportions, add the picture as an object and resize it.",
         ]),
         ("h", "Slide music"),
         ("steps", [
             "Choose <b>Music</b> in the insert bar.",
             "<b>Choose music</b> adds a track, or drop a file on the window. The key at its left plays it, the cross takes it out.",
             "While presenting, play, pause and seek the music in Live Control.",
         ]),
         ("tip", "Each slide can have its own music, so a song can start exactly when a slide appears."),
     ]},
    {"id": "charts", "title": "Charts", "summary": "18 chart types, from columns and pies to funnels and maps, with the data editor.",
     "blocks": [
         ("steps", [
             "Choose <b>Chart</b> in the insert bar and pick a type from the pictures.",
             "Type your numbers and labels in the data editor; the chart updates as you type.",
             "Double-click the chart later to change the data.",
             "<b>Chart type</b> in the Properties panel turns it into another chart; the numbers stay.",
             "Scatter chart: the first series runs along the bottom, the others go up. Waterfall: write each change (+ or −), the total is added for you.",
         ]),
         ("p", "Charts are exported to PowerPoint as real PowerPoint charts, so they stay editable there, and PowerPoint "
               "charts are turned back into Shine Up charts when you import. Half donut, radial bars, funnel, treemap and waterfall "
               "go over as pictures."),
     ]},
    {"id": "photos", "title": "Photos from the internet", "summary": "Find a free photo without leaving the slide.",
     "blocks": [
         ("steps", [
             "Choose <b>Media → Search on the internet</b> in the insert bar.",
             "Write what you are looking for, in your own language.",
             "Click a photo to put it on the slide, or drag it to its place.",
         ]),
         ("p", "The photos come from Pixabay and are free to use. Its filter for all ages is always on. Searching needs the internet; "
               "a photo on a slide does not."),
     ]},
    {"id": "comments", "title": "Comments", "summary": "Notes on slides for the people who make the presentation.",
     "blocks": [
         ("steps", [
             "Choose <b>Comment</b> in the insert bar or press <b>Ctrl+Shift+M</b>. With an object selected, the comment is about that object.",
             "Write it and press <b>Enter</b>. <b>Shift+Enter</b> starts a new line.",
             "Click the bubble on the slide to read and answer. The tick marks a comment as resolved.",
             "Type <b>@</b> to name somebody. The bell tells them when they open the presentation in their Shine Up, or at once while you edit together.",
         ]),
         ("p", "Comments are never seen in the show, in a PDF or in a video. They go to PowerPoint and come from it; a resolved comment "
               "is open again in PowerPoint."),
     ]},
    {"id": "diagram", "title": "Diagrams", "summary": "Steps, a cycle, a pyramid or an organisation chart made from a list.",
     "blocks": [
         ("steps", [
             "Choose <b>Diagram</b> in the insert bar and pick a kind: there are 41, in six groups.",
             "Write one item on each line. <b>Tab</b> puts a line under the one above, <b>Shift+Tab</b> takes it back.",
             "The small boxes under the list change the colours.",
             "For the kinds under <b>Pictures</b>, click an empty place in the preview and choose a picture. On the slide a double click does the same.",
             "Press <b>Add to slide</b>.",
         ]),
         ("p", "To change it later, select it and choose <b>Edit diagram</b>; another kind can be picked with the same list. If a text box with a list "
               "is selected when you choose <b>Diagram</b>, its lines are taken over. The parts are ordinary shapes: they can be coloured, "
               "animated and edited in PowerPoint."),
     ]},
    {"id": "password", "title": "Password", "summary": "A presentation that only opens with its password.",
     "blocks": [
         ("steps", [
             "Open the presentation, choose <b>⋯</b> and then <b>Password</b>.",
             "Write the password twice and press <b>Set password</b>.",
             "To change or remove it, open the same window again.",
         ]),
         ("p", "The slides, pictures, videos and music are encrypted on the disk as soon as the presentation is closed. While it is open "
               "its files can be read on this computer. The name stays visible. <b>If the password is forgotten, nobody can open the "
               "presentation again.</b> Files exported to PowerPoint, PDF or video have no password."),
     ]},
    {"id": "wheel", "title": "Name wheel", "summary": "Picks a name by chance in front of the class.",
     "blocks": [
         ("steps", [
             "Choose <b>Name wheel</b> in the insert bar and write one name on each line. You can paste a list, also from Excel.",
             "Press <b>Add to slide</b>. The names are kept on this computer for the next wheel.",
             "In the show, click the wheel or press <b>S</b>. In Live Control, press <b>Spin the wheel</b> under the slide.",
         ]),
         ("p", "Every name on the wheel is as likely as another. With <b>A chosen name leaves the wheel</b> on, nobody comes twice until "
               "all have had their turn. Double-click the wheel to change the names."),
     ]},
    {"id": "cloud", "title": "Word cloud", "summary": "Words on the slide, the frequent ones bigger" + ("; also live, from phones." if LIVE_CLOUD else "."),
     "blocks": [
         ("steps", [
             "Choose <b>Word cloud</b> in the insert bar and write one word on each line, or paste a text and turn on "
             "<b>Split the text into words</b>.",
             "Click a word in the picture to make it bigger or smaller, or to leave it out. Double-click the cloud to change it later.",
         ] + ([
             "For words from the audience, choose <b>From phones, live</b>, write a question and pick how many words each phone can send.",
             "In the show, people scan the QR code or type the 7-digit code. Their words appear as they come in.",
         ] if LIVE_CLOUD else [])),
     ] + ([
         ("p", "Tap a word once to mark it and again to remove it; the right-click menu brings removed words back. Obvious swear words "
               "are left out by themselves. <b>Next</b> closes the cloud and gives it the whole width, <b>previous</b> opens it again. "
               "Live words need an internet connection and are deleted when the show ends."),
     ] if LIVE_CLOUD else [])},
    {"id": "countdown", "title": "Countdown", "summary": "A clock on the slide for breaks, exercises and the start.",
     "blocks": [
         ("steps", [
             "Choose <b>Countdown</b> in the insert bar and pick how long it runs, or a time of day to count to.",
             "Set the exact time in the Properties panel: click the minutes or seconds and type, or use − and +.",
             "Pick one of 9 designs, such as a ring, a dial, a flip clock or a digital clock. Then set its colour, size and number spacing.",
         ]),
         ("p", "Under <b>When the time is up</b>, it can stay at 0:00, show a text of yours or go to the next slide. It can also ring "
               "at the end and turn red for the last 10 seconds."),
         ("p", "It starts when its slide is shown and keeps running if you go to another slide. Turn off "
               "<b>Start automatically</b> to start it yourself."),
         ("keys", [
             ("T", "Pause or go on"),
             ("+", "One more minute"),
             ("R", "Start again"),
         ]),
         ("tip", "The same three keys are on the screen: under the slide in Live Control, and at the bottom of a one-screen show when you "
                 "move the mouse."),
     ]},
    {"id": "design", "title": "Themes, templates and transitions", "summary": "The look of a presentation and how slides change.",
     "blocks": [
         ("list", [
             "<b>Themes</b> set the colours and fonts of the whole presentation. Shine Up has 30 presentation themes.",
             "<b>Templates</b> are ready-made presentations to start from: a business pitch, a lesson, a project plan, a thesis, a trip and more.",
             "<b>Layouts</b> give a new slide a ready arrangement of title, text and picture areas.",
             "For a layout of your own, right-click a slide in the list and choose <b>Slide layout › Save as layout</b>. It is then in the <b>+</b> menu. "
             "Change it in <b>⋯ → Slide master</b>, and the slides that use it change too.",
         ]),
         ("h", "Slide transitions"),
         ("p", "Choose how a slide appears from 30 transitions, <b>Push</b> and <b>Zoom</b> among them. Use the switch to "
               "give every slide the same transition. Transitions are kept when you export to PowerPoint."),
         ("p", "<b>Morph</b> moves what two slides share: duplicate a slide, change the place, size or colour of its objects "
               "on the copy, and give the copy this transition."),
         ("h", "Slide zoom"),
         ("p", "<b>Link › Slide zoom</b> in the insert bar puts small pictures of other slides on this one. In the show, click one to fly "
               "into that slide; with <b>Come back here afterwards</b> the next step brings you back. In PowerPoint the picture is a plain link."),
     ]},
    {"id": "present", "title": "Presenting", "summary": "Live Control, the audience screen, keys during a show and timers.",
     "blocks": [
         ("h", "Start a show"),
         ("steps", [
             "Connect the projector, TV or second monitor. In Windows, set the screens to <b>Extend</b> (Windows key + P).",
             "Press <b>F5</b> while you edit to start right away. For your own controls beside the show, open <b>Launch Slide</b> (Ctrl+3).",
             "Choose the saved presentation and the <b>audience screen</b>. Shine Up shows the real names of your screens; "
             "a screen plugged in later appears in the list too.",
             "The slides appear full screen on the audience screen; your screen shows the controls and the next slide.",
         ]),
         ("tip", "With only one screen, choose the preview in Live Control to rehearse."),
         ("h", "Live Control"),
         ("p", "The keys under the slide are what you use on the audience screen: pen, highlighter, laser, spotlight, magnifier, "
               "eraser and undo, stopwatch, <b>whiteboard</b>, black and white screen, freeze and captions. Draw straight on the slide."),
         ("p", "Click a slide on the left to look at it first, then <b>Take to air</b>. <b>Slide 2 / 10</b> above the slide jumps to any slide. "
               "The phone key at the top lets a phone move the slides. In a small window, keys that do not fit are in the <b>⋯</b> menu."),
         ("p", "On the phone, <b>Laser</b> turns the phone into a pointer: turn it and the dot on the slide follows. <b>Sensitivity</b> sets how "
               "far it goes, <b>Centre</b> puts it in the middle. Without internet, drag the dot with a finger. The laser is quickest "
               "with the phone and the computer on the same Wi-Fi."),
         ("p", "A 3D model on the slide has a dashed frame on the phone: drag inside it to turn the model."),
         ("h", "Objects to move during the show"),
         ("p", "For matching, sorting and filling gaps: choose an object and turn on <b>Can be moved in the show</b> on the right, or with "
               "a right click. In the show it is dragged with a finger, a pen or the mouse; what is not marked stays where it is."),
         ("p", "The presentation itself does not change. <b>Put the objects back</b> in the show's right-click menu starts the slide again."),
         ("h", "Keys during a show"),
         ("keys", [
             ("→  ·  Page Down  ·  Space", "Next slide"),
             ("←  ·  Page Up  ·  Backspace", "Previous slide"),
             ("Home  ·  End", "First and last slide"),
             ("B", "Black screen; press B again to bring the slide back"),
             ("W", "White screen; press W again to bring the slide back"),
             ("D", "Whiteboard; press D again to bring the slide back"),
             ("H", "Freeze the audience screen while you look at other slides"),
             ("Esc", "Show the current slide again on the audience screen"),
         ]),
         ("h", "Timers"),
         ("p", "Live Control has stopwatches for your talk. Add another stopwatch with the timer tools. <b>Pause</b> keeps the time, "
               "<b>Lap</b> notes the current time while the clock runs, <b>Reset</b> clears the time and laps."),
         ("p", "<b>Presentation history</b> in the logo menu lists the shows you have given."),
     ]},
    {"id": "remote", "title": "Presenter remote", "summary": "Using a clicker and choosing what its buttons do.",
     "blocks": [
         ("p", "Most presenter remotes (clickers) work straight away: they send Page Down / Page Up, the arrow keys, B, W or F5, "
               "which Shine Up already understands. Plug in the remote's USB receiver; no driver is needed."),
         ("steps", [
             "Open <b>Settings</b> (Ctrl+,) and go to <b>Presenting</b>; <b>Presenter remote</b> is there.",
             "Press a button on your remote: Shine Up shows which key it sends and what it does.",
             "Assign a different action to any key if you like. <b>Default keys</b> brings back the usual setup.",
         ]),
         ("tip", "During a show, the remote's start button brings the slide back after a black or white screen. F5 still starts the show."),
     ]},
    {"id": "files", "title": "Import and export", "summary": "PowerPoint, Google Slides, PDF and pictures.",
     "blocks": [
         ("h", "Import"),
         ("steps", [
             "Press <b>Ctrl+Shift+O</b> (or <b>PowerPoint / Google Slides / PDF</b> on Home).",
             "Choose a <b>.shineup</b> file, a <b>.pptx</b> file, a Google Slides presentation downloaded as PowerPoint, or a <b>PDF</b>.",
             "Shine Up turns it into a new presentation: text stays editable, and pictures, shapes, charts and notes come along.",
         ]),
         ("warn", "If a font used in the file is not installed on your computer, Windows shows a similar font, so lines can wrap a little differently."),
         ("h", "Print"),
         ("p", "Press <b>Ctrl+P</b>, or choose <b>Export › Print</b>. The preview shows each sheet as it will come out."),
         ("list", [
             "<b>Slides</b>: one slide on each sheet.",
             "<b>Handout</b>: 2, 3, 4, 6 or 9 slides on a sheet. With 3, there are lines for writing beside each slide.",
             "<b>Notes</b>: the slide with its speaker notes below. Long notes go on on the next sheet.",
             "<b>Chosen slides</b> prints the numbers you type, such as <b>1-3, 5</b>. <b>All slides</b> leaves out skipped slides.",
             "<b>Save as PDF</b> keeps the same sheets as a file.",
         ]),
         ("h", "Export"),
         ("list", [
             "<b>Settings › Backup</b> keeps a copy of every presentation in a folder you choose, such as one on a USB stick.",
             "<b>Export as Shine Up file</b> puts the whole presentation, with its pictures, videos, music and notes, in one <b>.shineup</b> file. "
             "On another computer with Shine Up, a double click opens it. A presentation with a password stays encrypted.",
             "<b>Export to PowerPoint</b> saves a .pptx file, with charts, videos, groups and transitions.",
             "<b>Export to Google Slides</b> saves a .pptx file for Google: in Google Slides choose <i>File › Import slides</i>, "
             "or upload the file to Google Drive and open it with Google Slides.",
             "<b>Export to PDF</b> saves every slide as a page, ready to send or print. Skipped slides are left out.",
             "<b>This slide as image</b> saves the current slide as a 1920 × 1080 PNG picture.",
         ]),
     ]},
    {"id": "safe", "title": "Saving, recovery and the recycle bin", "summary": "How your work is kept safe.",
     "blocks": [
         ("list", [
             "<b>Ctrl+S</b> saves. The first time, you name the presentation.",
             "Every save keeps a version. <b>⋯ → Version history</b> shows them; restore one, or open it as a copy. Older ones are thinned out with time. "
             "They stay on this computer, and with a password they are encrypted too.",
             "While you work, Shine Up keeps a draft in the background. If Shine Up or Windows closes unexpectedly, you are "
             "offered the draft (<b>Recover</b>) the next time Shine Up starts. <b>Don't show again</b> stops offering "
             "that one draft; other drafts are still offered.",
             "Deleting a presentation in <b>All slides</b> moves it to the <b>recycle bin</b>, where you can restore it.",
         ]),
         ("warn", "Emptying the recycle bin deletes its presentations permanently."),
     ]},
    {"id": "settings", "title": "Settings", "summary": "Theme, language, your account and how Shine Up behaves.",
     "blocks": [
         ("p", "Open Settings with <b>Ctrl+,</b> or from the logo menu, then pick a category on the left."),
         ("list", [
             "<b>App theme</b>: light, dark, or follow Windows.",
             "<b>Language</b>: Turkish, English, German, French, Spanish, Italian, Portuguese or Dutch.",
             "<b>Startup page</b> and <b>Open last presentation at startup</b>: what you see when Shine Up opens.",
             "<b>Search settings</b>: type a word to find a setting in any category.",
             "<b>Default slide color</b>: the background of new slides.",
             "<b>Slide size</b>, <b>Font</b> and <b>Text size</b> under Editing: what new presentations and new text boxes begin with.",
             "<b>Account</b>: create an account or sign in with Google or a code by email; your name and picture, signing out and "
             "deleting the account are here too.",
             "<b>Privacy</b>: what stays on this computer, what goes to the phone, and <b>Download my data</b>.",
             "<b>Shine Up Pro</b>: paste a <b>key code</b> here to open Pro on this computer; it works without an account and offline.",
             "<b>Presenting</b> and <b>Video</b>: the buttons on the show, what a tap on the slide does, and how videos are exported.",
             "<b>Default settings</b> under About puts everything back; your language and presentations stay.",
             "<b>Use animations</b>, <b>Enable keyboard shortcuts</b>, <b>Confirm before deleting</b> and <b>Confirm before closing a tab</b>.",
             "<b>Presenter remote</b>: see <i>Presenter remote</i> in this help.",
         ]),
     ]},
    {"id": "updates", "title": "Updates and feedback", "summary": "Getting new versions and telling us what you think.",
     "blocks": [
         ("p", "Shine Up checks for a new version when it starts. When there is one, it is installed before the "
               "window opens. Your settings and presentations stay where they are. Without internet Shine Up opens as usual, and a slow "
               "download goes on behind the window and is installed at the next start. Nothing interrupts a running show."),
         ("list", [
             "Check by hand: <b>Help</b> in the bar below › <b>Check for updates</b>.",
             "If Windows asks for permission, choose <b>Yes</b> to let the update install.",
             "If Windows Security or your antivirus stops the download, Shine Up offers the download page on GitHub instead.",
         ]),
         ("h", "Send feedback"),
         ("p", "<b>Help</b> in the bar below › <b>Send feedback</b>: pick a face from 😞 to 😍 and write a few words. "
               "We read every message."),
     ]},
    {"id": "keys", "title": "Keyboard shortcuts", "summary": "Every shortcut in one place.",
     "blocks": [
         ("p", "Shortcuts can be turned off in Settings › Editing › <b>Enable keyboard shortcuts</b>."),
         ("h", "Presentations and windows"),
         ("keys", [
             ("Ctrl+N", "Create a presentation"),
             ("Ctrl+O", "Open a saved presentation"),
             ("Ctrl+Shift+O", "Import PowerPoint, Google Slides or PDF"),
             ("Ctrl+P", "Print"),
             ("Ctrl+S", "Save"),
             ("Ctrl+1", "Home"),
             ("Ctrl+2", "All slides"),
             ("F5", "Start the show from the first slide"),
             ("Shift+F5", "Start from the open slide"),
             ("Ctrl+3", "Live Control"),
             ("Ctrl+,", "Settings"),
             ("Ctrl+H", "Help"),
             ("Ctrl+Tab  ·  Ctrl+Shift+Tab", "Next / previous tab"),
             ("Ctrl+W  ·  Ctrl+Shift+W", "Close the tab / close the other tabs"),
             ("Ctrl+Shift+T", "Reopen the last closed tab"),
             ("F11", "Full screen on or off"),
         ]),
         ("h", "Editing"),
         ("keys", [
             ("Ctrl+M", "New slide"),
             ("Ctrl+Z  ·  Ctrl+Y", "Undo / redo"),
             ("Ctrl+X  ·  Ctrl+C  ·  Ctrl+V  ·  Ctrl+D", "Cut / copy / paste / duplicate"),
             ("Ctrl+A", "Select everything on the slide"),
             ("Delete", "Delete the selection"),
             ("Ctrl+F", "All text: find, replace and edit on one page"),
             ("Ctrl+B  ·  Ctrl+I  ·  Ctrl+U", "Bold / italic / underline: the marked words, or the whole text"),
             ("Ctrl+G  ·  Ctrl+Shift+G", "Group / ungroup"),
             ("Shift + drag", "Move along one axis"),
             ("Alt + drag", "Move without snapping"),
             ("Ctrl+=  ·  Ctrl+-  ·  Ctrl+0", "Zoom in / out / fit"),
             ("Ctrl++  ·  Ctrl+=", "While typing: superscript / subscript"),
             ("Esc", "Stop typing, then clear the selection"),
         ]),
         ("h", "During a show"),
         ("keys", [
             ("→  ·  ←  ·  Page Down  ·  Page Up", "Next / previous slide"),
             ("B  ·  W", "Black / white screen (again to return)"),
             ("H", "Freeze the audience screen"),
             ("Esc", "Show the current slide again"),
             ("S", "Spin the name wheel"),
             ("T  ·  +  ·  R", "Countdown: pause / one more minute / start again"),
         ]),
     ]},
    {"id": "trouble", "title": "Troubleshooting", "summary": "Answers to the most common problems.",
     "blocks": [
         ("h", "“Windows protected your PC” when installing"),
         ("p", "Shine Up is new and not yet digitally signed, so Windows may show this for the installer. Click <b>More info</b>, "
               "then <b>Run anyway</b>. Download Shine Up only from its GitHub releases page or its website."),
         ("h", "The audience screen stays empty or shows my desktop"),
         ("list", [
             "Press Windows key + P and choose <b>Extend</b>; with <i>Duplicate</i> both screens show the same picture.",
             "In Live Control, choose the right screen as the audience screen.",
             "Plugged the screen in after opening Live Control? It appears in the list after a moment.",
         ]),
         ("h", "Keys or the remote do nothing"),
         ("list", [
             "Check Settings › Editing › <b>Enable keyboard shortcuts</b>.",
             "While you are typing in a text box only saving, printing, finding, a new slide and starting the show work by key; for the others press Esc first.",
             "Remote keys act only on the Live Control page. Test the remote in Settings › <b>Presenting</b>.",
         ]),
         ("h", "An imported file looks a little different"),
         ("p", "Install the fonts the file uses, then import it again. Very complex PowerPoint effects are simplified."),
         ("h", "The update did not install"),
         ("p", "Download the newest installer from the GitHub releases page and run it; it installs over your current version and keeps your work."),
         ("h", "Still stuck?"),
         ("p", "Send us a message with Help in the bar below › <b>Send feedback</b>, or open an issue on GitHub. Tell us what you did "
               "and what happened."),
     ]},
]


TR = [
    {"id": "start", "title": "Başlarken", "summary": "Shine Up ne yapar ve ilk sunumunu nasıl hazırlarsın.",
     "blocks": [
         ("p", "Shine Up, Windows için bir sunum uygulamasıdır. Slaytlarını tasarlarsın, sonra onları ikinci bir ekranda "
               "(projeksiyon, televizyon ya da monitör) sunarsın; kontroller, sıradaki slayt ve zamanlayıcılar senin ekranında kalır."),
         ("h", "Ana bölümler"),
         ("list", [
             "<b>Ana ekran</b> (Ctrl+1): son sunumların ve sunum oluşturma, açma ya da içe aktarma düğmeleri.",
             "<b>Tüm slaytlar</b> (Ctrl+2): kayıtlı tüm sunumlar; arama, sabitleme ve geri dönüşüm kutusu.",
             "<b>Sunumu başlat</b> (Ctrl+3): sunum yaptığın Canlı Kontrol.",
             "<b>Logo menüsü</b>: alttaki barın ortasındaki Shine Up logosuna tıkla; tüm komutlar, ayarlar, yardım ve güncellemeler buradadır.",
         ]),
         ("h", "İlk sunumunu hazırla"),
         ("steps", [
             "<b>Ctrl+N</b>'ye bas (ya da Ana ekranda <b>Sunum oluştur</b>'a tıkla).",
             "<b>Boş</b> başla, hazır bir <b>şablon</b> seç ya da bir PowerPoint, Google Slaytlar veya PDF dosyasını <b>içe aktar</b>.",
             "Slaytları düzenle: bir nesneyi seçmek için tıkla, yazı yazmak için metne çift tıkla.",
             "<b>Ctrl+S</b>'ye bas ve sunuma bir ad ver. Sonraki kayıtlar aynı adı kullanır.",
             "Sunmak için <b>F5</b>'e, açık slayttan başlamak için <b>Shift+F5</b>'e bas.",
         ]),
         ("tip", "Her sunum, tarayıcıdaki gibi kendi sekmesinde açılır. Ctrl+Tab sonraki sekmeye geçer, Ctrl+W sekmeyi kapatır, "
                 "Ctrl+Shift+T son kapattığın sekmeyi yeniden açar."),
     ]},
    {"id": "edit", "title": "Slaytları düzenleme", "summary": "Düzenleyici, seçme, taşıma, hizalama ve geri alma.",
     "blocks": [
         ("p", "Düzenleyicinin üç bölümü vardır: solda <b>slayt listesi</b>, ortada <b>tuval</b>, sağda <b>Özellikler / Katmanlar</b> "
               "paneli. <b>Ekleme çubuğu</b> tuvalin hemen altındadır."),
         ("h", "Slaytlar"),
         ("list", [
             "<b>Ctrl+M</b> ya da slayt listesindeki ekle düğmesiyle boş bir slayt ekle.",
             "Düzenlemek için listedeki slayta tıkla. Slaytın menüsünden kopyalayabilir, silebilir ya da sunumda atlayabilirsin.",
             "Atlanan slayt dosyada kalır ama sunumda gösterilmez: taslaklar ve yedek slaytlar için kullanışlıdır.",
         ]),
         ("h", "Tüm yazılar tek yerde"),
         ("p", "Sunumdaki bütün yazıları, her slaytın küçük resmiyle birlikte tek sayfada görmek için <b>Ctrl+F</b>'ye "
               "(ya da slayt listesinin üstündeki yazı düğmesine) bas."),
         ("list", [
             "İstediğin yazıyı değiştir: slayt ve küçük resmi de onunla değişir. <b>Tab</b> sonraki yazıya geçer.",
             "<b>Bul</b> ve <b>Değiştir</b> tablolar ve anketler dahil bütün slaytlarda birden çalışır.",
             "<b>Ctrl+Enter</b> imleçten sonraki yazıyı, gerisi aynı olan yeni bir slayta taşır.",
             "<b>Konuşmacı notları</b>'nı açarsan bütün slaytların notlarını da oradan yazarsın.",
             "Bir slaytı düzenleyicide açmak için resmine tıkla. <b>Esc</b> çalıştığın slayta döner.",
         ]),
         ("h", "HTML ile yazılmış sunumlar"),
         ("list", [
             "Slaytta, sunum sırasında çalışır: ok tuşları önce onun kendi slaytlarını gezer, <b>Esc</b> çıkar.",
             "Değiştirmek için düzenleyicide seç, <b>Kodu düzenle</b>ye bas. PDF ve PowerPoint dosyasında yalnızca resmi bulunur.",
             "Dosyalarına ulaşamaz. Başkasından gelen sayfa yalnızca sen <b>Başlat</b>a basınca çalışır.",
         ]),
         ("h", "Arkadaşlarınla düzenleme"),
         ("list", [
             "<b>⋯ → Birlikte düzenle</b>yi aç, kodu arkadaşlarına ver. Onlar da ana ekranda <b>Kodla katıl ve düzenle</b>yi seçer. Bir sunumu en çok on kişi düzenleyebilir.",
             "Bütün bilgisayarlar aynı ağda olmalı, herkes giriş yapmış olmalı.",
             "Bir arkadaşının tuttuğu nesnede adı yazar; bırakınca sen değiştirebilirsin. Geri al yalnız senin yaptıklarını geri alır.",
             "Bu sırada ana ekrana dönebilirsin. Paylaşan kişi sekmeyi kapatınca biter, sunum herkeste kalır.",
         ]),
         ("h", "Nesneleri seçme ve değiştirme"),
         ("list", [
             "Bir nesneyi seçmek için bir kez tıkla. <b>Ctrl+tıklama</b> seçime başka nesneler ekler.",
             "Taşımak için sürükle; boyutlandırmak için köşe ya da kenar tutamağını sürükle.",
             "<b>Özellikler</b> paneli seçimin rengini, çerçevesini, boyutunu, yazı tipini, efektlerini ve daha fazlasını değiştirir.",
             "<b>Katmanlar</b> paneli üst üste sırayı değiştirir ve slaytta tıklayamadığın nesnelerin kilidini açar.",
             "<b>Ctrl+G</b> seçimi gruplar, <b>Ctrl+Shift+G</b> grubu çözer.",
             "Başka programda kopyaladığın yazı ve resim <b>Ctrl+V</b> ile slayta gelir; YouTube videosunun bağlantısı da öyle.",
             "Slayt listesine sağ tıklayıp <b>Başka sunumdan slayt al</b>'ı seç: daha önce yaptığın slaytları getirir.",
             "<b>Ctrl+C</b>, <b>Ctrl+V</b> ve <b>Ctrl+D</b> kopyalar, yapıştırır ve çoğaltır. <b>Delete</b> seçimi siler.",
             "<b>Ctrl+Z</b> geri alır, <b>Ctrl+Y</b> ya da <b>Ctrl+Shift+Z</b> yineler.",
         ]),
         ("h", "Hassas yerleştirme"),
         ("list", [
             "Sürüklerken kılavuz çizgileri çıkar; nesneleri birbirine ve slaytın ortasına, kenarlarına hizalar.",
             "Bir gösterge tam konumu ve boyutu gösterir.",
             "Sürüklerken <b>Shift</b>'e basılı tutarsan nesne yalnızca tek eksende hareket eder.",
             "Fotoğraf boyutlanırken oranını korur. <b>Shift</b>'e basılı tutarsan enini ve boyunu serbestçe değiştirirsin.",
             "Sürüklerken <b>Alt</b>'a basılı tutarsan kılavuzlara yapışmadan serbestçe taşırsın.",
             "<b>Ok tuşları</b> seçimi küçük adımlarla kaydırır.",
         ]),
         ("h", "Yakınlaştırma ve touchpad"),
         ("p", "<b>Ctrl+=</b> ve <b>Ctrl+-</b> yakınlaştırır ve uzaklaştırır, <b>Ctrl+0</b> slaytı yeniden sığdırır. Touchpad'de iki "
               "parmakla sıkıştırarak yakınlaştırır, iki parmakla kaydırarak gezinirsin."),
     ]},
    {"id": "content", "title": "Metin, şekiller ve çizim", "summary": "Yazı yazma, şekiller, çizgiler, kalemler ve şekil efektleri.",
     "blocks": [
         ("h", "Metin"),
         ("list", [
             "Ekleme çubuğundan bir metin kutusu ekle ya da içine yazmak için bir şekle çift tıkla.",
             "<b>Enter</b> yeni satır başlatır. <b>Esc</b> yazmayı bitirir ve nesneyi seçili bırakır; ikinci Esc seçimi kaldırır.",
             "Yazarken Ctrl+Z yazdıklarını geri alır; metnin dışında tüm düzenlemeyi geri alır.",
             "Yazı tipi, boyut, renk, kalın, italik ve hizalama Özellikler panelindedir.",
             "Yanlarındaki <b>x²</b> ve <b>x₂</b>, seçili harfleri ya da bundan sonra yazdığını yukarı veya aşağı alır. Normale dönmek için yeniden bas.",
         ]),
         ("h", "Denklemler"),
         ("list", [
             "Ekleme çubuğundaki <b>Denklem</b> bir pencere açar: yaz ya da bir işarete bas, boş kutuları doldur. <b>Tab</b> sonraki kutuya geçer.",
             "<b>El yazısı</b> bölümünde denklemi kalemle, parmakla ya da fareyle çiz. Bilgisayarında okunur ve üstteki alana gelir; yanlış okunanı orada düzeltebilirsin.",
             "<b>/</b> önündekini kesre çevirir, <b>^</b> yukarı, <b>_</b> aşağı gider, <b>→</b> dışarı çıkar.",
             "Slayttaki bir denklemi değiştirmek için ona çift tıkla.",
             "Anket ve yarışma sorusunda aynı işaretler sorunun üstünde durur, şıklarda da çalışır.",
         ]),
         ("h", "Excel'den tablo"),
         ("list", [
             "Excel'de hücreleri kopyala, slayta tıkla ve <b>Ctrl+V</b>'ye bas. Renkleri ve birleşik hücreleriyle düzenlenebilir bir tablo olur.",
             "Bir tablonun hücresi seçiliyken Ctrl+V, tabloyu o hücreden başlayarak doldurur.",
             "Excel ya da CSV dosyasını slayta bırak veya <b>Tablo › Excel'den…</b> seç. Birkaç sayfa ya da uzun bir liste varsa istediğin bölümü işaretle ya da listeyi birkaç slayta böl.",
             "Dosyadan gelen tablo dosyayı izler: Excel'de kaydettiğinde yeni sayılar birkaç saniye içinde slayta gelir. Elle değiştirdiğin hücre, Excel'de o hücre değişene kadar yazdığın gibi kalır. Durdurmak için tabloyu seç ve <b>Excel dosyasını izle</b> işaretini kaldır. Yapıştırdığın tablonun arkasında dosya yoktur; hücrelerini yeniden kopyala.",
             "Sayılar Excel'deki gibi sağda durur. Paneldeki <b>Hizalama</b> seçili hücreleri ya da bütün tabloyu değiştirir.",
         ]),
         ("h", "Şekiller ve çizgiler"),
         ("p", "Ekleme çubuğundaki <b>Şekiller</b>; dikdörtgen, daire, yıldız, ok, konuşma balonu ve daha fazlasını sunar. "
               "<b>Çizgiler</b>; düz, dirsekli ve eğri çizgiler ile oklar sunar. Yeni şekiller gri gelir; dolguyu ve çerçeveyi "
               "Özellikler panelinden değiştir."),
         ("h", "Çizim"),
         ("p", "<b>Çizim</b>; kalem, kurşun kalem, fırça, işaretleyici, vurgulayıcı ve silgi sunar. Fareyle, kalemle ya da "
               "dokunmatik ekranla çiz; her çizgi taşıyabileceğin ya da silebileceğin bir nesne olur."),
         ("h", "Şekil efektleri"),
         ("p", "Özellikler panelinden bir nesneye giriş efekti ver: <b>Soldurma</b>, <b>Yüksel</b>, <b>Büyü</b>, "
               "<b>Kayarak gel</b> ya da <b>Daktilo</b> (metin harf harf çıkar). Efektler sunum sırasında oynar."),
         ("p", "<b>Animasyon</b> bölümündeki <b>Başlangıç</b>, efektin ne zaman başlayacağını söyler. <b>Bir nesneye tıklayınca</b> "
               "seçilirse sunumda o nesneye tıklanmasını bekler: soruya tıklarsın, cevabı gelir; hangisini istersen onu önce açarsın. "
               "Başka bir yere tıklamak her zamanki gibi ilerletir."),
     ]},
    {"id": "media", "title": "Resim, video ve müzik", "summary": "Resim, GIF ve video ekleme, arka planlar ve slayt müziği.",
     "blocks": [
         ("list", [
             "Dosya Gezgini'nden bir resim ya da video dosyasını slayta sürükle veya ekleme çubuğunu kullan.",
             "Resimler (PNG, JPG ve diğerleri), hareketli GIF'ler ve videolar (MP4, MOV, WEBM, MKV, AVI, WMV) desteklenir.",
             "Oynatmak, ne zaman başlayacağını seçmek ya da kırpmak için videoya tıkla: hepsi Özellikler panelinde.",
             "<b>Videoyu kırp</b> ya da videoya çift tıklama: iki turuncu kulbu başlayacağı ve biteceği yere çek. Yalnız o bölüm oynar. Dosya olduğu gibi kalır, <b>Videonun tamamı</b> hepsini geri getirir.",
             "<b>Arka plan resmi</b> tüm slaytı kapladığı için 16:9 olmalıdır (örneğin 1920 × 1080). Başka oranlardaki resimleri "
             "nesne olarak ekleyip boyutlandır.",
         ]),
         ("h", "Slayt müziği"),
         ("steps", [
             "Ekleme çubuğunda <b>Müzik</b>'i seç.",
             "<b>Müzik seç</b> parça ekler; dosyayı pencereye de bırakabilirsin. Soldaki tuş dinletir, çarpı kaldırır.",
             "Sunum sırasında müziği Canlı Kontrol'den oynat, duraklat ve ileri-geri sar.",
         ]),
         ("tip", "Her slaytın kendi müziği olabilir; böylece bir şarkı tam slayt göründüğünde başlar."),
     ]},
    {"id": "charts", "title": "Grafikler", "summary": "Veri düzenleyiciyle 18 grafik türü: sütundan pastaya, huniden ağaç haritasına.",
     "blocks": [
         ("steps", [
             "Ekleme çubuğunda <b>Grafik</b>'i seç ve resimlerden bir tür seç.",
             "Sayılarını ve etiketlerini veri düzenleyiciye yaz; grafik sen yazarken güncellenir.",
             "Verileri sonra değiştirmek için grafiğe çift tıkla.",
             "Özellikler panelindeki <b>Grafik türü</b> onu başka bir grafiğe çevirir; sayılar kalır.",
             "Dağılım grafiği: ilk seri altta yatay durur, diğerleri yukarı çıkar. Şelale: her değişimi yaz (+ ya da −), toplam kendiliğinden eklenir.",
         ]),
         ("p", "Grafikler PowerPoint'e gerçek PowerPoint grafikleri olarak aktarılır, orada da düzenlenebilir kalır. İçe "
               "aktarırken PowerPoint grafikleri yeniden Shine Up grafiğine dönüşür. Yarım halka, halka çubuk, huni, ağaç haritası "
               "ve şelale resim olarak gider."),
     ]},
    {"id": "photos", "title": "İnternetten fotoğraf", "summary": "Slayttan ayrılmadan ücretsiz fotoğraf bul.",
     "blocks": [
         ("steps", [
             "Ekleme çubuğundan <b>Medya → İnternette ara</b>'yı seç.",
             "Aradığını kendi dilinde yaz.",
             "Fotoğrafa tıkla, slayta gelsin; ya da sürükleyip istediğin yere bırak.",
         ]),
         ("p", "Fotoğraflar Pixabay'den gelir ve ücretsiz kullanılır. Her yaşa uygunluk süzgeci hep açıktır. Aramak için internet gerekir; "
               "slayta eklenen fotoğraf için gerekmez."),
     ]},
    {"id": "comments", "title": "Yorumlar", "summary": "Sunumu hazırlayanlar için slaytlara notlar.",
     "blocks": [
         ("steps", [
             "Ekleme çubuğundan <b>Yorum</b>'u seç ya da <b>Ctrl+Shift+M</b>'ye bas. Bir öge seçiliyse yorum o ögeye yazılır.",
             "Yaz ve <b>Enter</b>'a bas. <b>Shift+Enter</b> yeni satır açar.",
             "Okumak ve yanıtlamak için slayttaki balona tıkla. Tik işareti yorumu çözüldü yapar.",
             "Birini etiketlemek için <b>@</b> yaz. Sunumu kendi Shine Up'ında açınca, birlikte düzenliyorsanız hemen, ona bildirim gelir.",
         ]),
         ("p", "Yorumlar sunumda, PDF'te ve videoda görünmez. PowerPoint'e gider, oradan da gelir; çözülmüş yorum PowerPoint'te yine açık görünür."),
     ]},
    {"id": "diagram", "title": "Diyagramlar", "summary": "Bir listeden adımlar, döngü, piramit ya da kuruluş şeması yapar.",
     "blocks": [
         ("steps", [
             "Ekleme çubuğunda <b>Diyagram</b>'ı seç ve türünü belirle: altı grupta 41 tür var.",
             "Her satıra bir madde yaz. <b>Tab</b> satırı üsttekinin altına alır, <b>Shift+Tab</b> geri çıkarır.",
             "Listenin altındaki küçük kutular renkleri değiştirir.",
             "<b>Resimli</b> türlerde önizlemedeki boş yere tıklayıp resmi seç. Slaytta boş yere çift tıklamak da aynı işi yapar.",
             "<b>Slayta ekle</b>'ye bas.",
         ]),
         ("p", "Sonradan değiştirmek için diyagramı seçip <b>Diyagramı düzenle</b>'ye bas; aynı listeyle başka bir tür de seçebilirsin. "
               "<b>Diyagram</b>'a basarken listeli bir yazı kutusu seçiliyse satırları alınır. Parçalar sıradan şekillerdir: "
               "renkleri değişir, animasyon alır ve PowerPoint'te düzenlenir."),
     ]},
    {"id": "password", "title": "Parola", "summary": "Yalnız parolasıyla açılan sunum.",
     "blocks": [
         ("steps", [
             "Sunumu aç, <b>⋯</b> düğmesine ve ardından <b>Parola</b>'ya bas.",
             "Parolayı iki kez yaz ve <b>Parola koy</b>'a bas.",
             "Değiştirmek ya da kaldırmak için aynı pencereyi yeniden aç.",
         ]),
         ("p", "Sunum kapanınca slaytlar, resimler, videolar ve müzikler diskte şifrelenir. Açık olduğu sürece dosyaları bu bilgisayarda "
               "okunabilir. Adı görünür kalır. <b>Parola unutulursa sunumu bir daha kimse açamaz.</b> PowerPoint, PDF ya da video "
               "olarak dışa aktardığın dosyalarda parola olmaz."),
     ]},
    {"id": "wheel", "title": "İsim çarkı", "summary": "Sınıfın önünde rastgele bir ad seçer.",
     "blocks": [
         ("steps", [
             "Ekleme çubuğundan <b>İsim çarkı</b>'nı seç ve her satıra bir ad yaz. Hazır listeyi Excel'den de yapıştırabilirsin.",
             "<b>Slayta ekle</b>'ye bas. Adlar sonraki çark için bu bilgisayarda saklanır.",
             "Sunumda çarka tıkla ya da <b>S</b>'ye bas. Canlı Kontrol'de slaytın altındaki <b>Çarkı çevir</b>'e bas.",
         ]),
         ("p", "Çarktaki her adın şansı eşittir. <b>Seçilen ad çarktan çıksın</b> açıkken herkese sıra gelmeden kimse ikinci kez çıkmaz. "
               "Adları değiştirmek için çarka çift tıkla."),
     ]},
    {"id": "cloud", "title": "Kelime bulutu", "summary": "Slaytta kelimeler, çok geçenler büyük" + ("; istersen telefondan canlı." if LIVE_CLOUD else "."),
     "blocks": [
         ("steps", [
             "Ekleme çubuğundan <b>Kelime bulutu</b>'nu seç ve her satıra bir kelime yaz ya da bir metin yapıştırıp "
             "<b>Metni kelimelere ayır</b>'ı aç.",
             "Resimde bir kelimeye tıklayıp büyüt, küçült ya da çıkar. Sonradan değiştirmek için buluta çift tıkla.",
         ] + ([
             "Kelimeler sınıftan gelsin istersen <b>Telefondan canlı</b>'yı seç, soruyu yaz ve her telefonun kaç kelime yollayacağını belirle.",
             "Sunumda herkes QR kodu okutur ya da 7 haneli kodu yazar. Kelimeler geldikçe ekranda belirir.",
         ] if LIVE_CLOUD else [])),
     ] + ([
         ("p", "Bir kelimeye bir kez dokununca işaretlenir, bir daha dokununca kalkar; sağ tık menüsü kaldırılanları geri getirir. Açık "
               "küfürler kendiliğinden gösterilmez. <b>İleri</b> alımı kapatıp bulutu genişletir, <b>geri</b> yeniden açar. "
               "Canlı kelimeler internet ister ve sunum bitince silinir."),
     ] if LIVE_CLOUD else [])},
    {"id": "countdown", "title": "Geri sayım", "summary": "Mola, alıştırma ve başlangıç için slaytta bir saat.",
     "blocks": [
         ("steps", [
             "Ekleme çubuğunda <b>Geri sayım</b>'ı seç; ne kadar süreceğini ya da hangi saate kadar sayacağını belirle.",
             "Tam süreyi Özellikler panelinde ayarla: dakikaya ya da saniyeye tıklayıp yaz veya − ve + düğmelerini kullan.",
             "9 tasarımdan birini seç: halka, kadran, kartlı saat, dijital saat gibi. Sonra rengini, boyutunu ve sayı aralığını ayarla.",
         ]),
         ("p", "<b>Süre bitince</b> 0:00'da kalabilir, yazdığın bir yazıyı gösterebilir ya da sonraki slayta geçebilir. İstersen "
               "bitince zil çalar ve son 10 saniyede kırmızıya döner."),
         ("p", "Slaytı açılınca başlar; başka slayta geçsen de saymayı sürdürür. Kendin başlatmak için "
               "<b>Slayta girince başlat</b>'ı kapat."),
         ("keys", [
             ("T", "Durdur ya da devam et"),
             ("+", "Bir dakika ekle"),
             ("R", "Baştan başlat"),
         ]),
         ("tip", "Aynı üç düğme ekranda da var: Canlı Kontrol'de slaytın altında, tek ekranlı sunumda ise fareyi oynatınca en altta."),
     ]},
    {"id": "design", "title": "Temalar, şablonlar ve geçişler", "summary": "Sunumun görünümü ve slaytların nasıl değiştiği.",
     "blocks": [
         ("list", [
             "<b>Temalar</b> tüm sunumun renklerini ve yazı tiplerini belirler. Shine Up'ta 30 sunum teması vardır.",
             "<b>Şablonlar</b> başlangıç için hazır sunumlardır: iş sunumu, ders, proje planı, tez, gezi ve başkaları.",
             "<b>Düzenler</b> yeni bir slayta başlık, metin ve resim alanlarının hazır yerleşimini verir.",
             "Kendi düzenin için listede bir slayta sağ tıkla, <b>Slayt düzeni › Düzen olarak kaydet</b>'i seç. Düzen artık <b>+</b> menüsünde olur. "
             "<b>⋯ → Asıl şablon</b>'ta değiştirince onu kullanan slaytlar da değişir.",
         ]),
         ("h", "Slayt geçişleri"),
         ("p", "Slaytın nasıl geleceğini 30 geçiş arasından seç; <b>İtme</b> ve <b>Yakınlaştır</b> bunlardan ikisi. "
               "Tüm slaytlara aynı geçişi vermek için anahtarı kullan. Geçişler PowerPoint'e aktarırken korunur."),
         ("h", "Slayt yakınlaştırma"),
         ("p", "Ekleme çubuğunda <b>Bağlantı › Slayt yakınlaştırma</b>, başka slaytların küçük resimlerini bu slayta koyar. Sunumda birine "
               "tıklayınca o slayda yakınlaşılır; <b>Sonra buraya dön</b> açıksa sonraki adım geri getirir. PowerPoint'te resim düz bir bağlantıdır."),
     ]},
    {"id": "present", "title": "Sunum yapma", "summary": "Canlı Kontrol, seyirci ekranı, sunum sırasında tuşlar ve zamanlayıcılar.",
     "blocks": [
         ("h", "Sunumu başlat"),
         ("steps", [
             "Projeksiyonu, televizyonu ya da ikinci monitörü bağla. Windows'ta ekranları <b>Genişlet</b> olarak ayarla (Windows tuşu + P).",
             "Düzenlerken <b>F5</b>'e basınca sunum hemen başlar. Gösterinin yanında kendi denetimlerin için <b>Sunumu başlat</b>'ı (Ctrl+3) aç.",
             "Kayıtlı sunumu ve <b>seyirci ekranını</b> seç. Shine Up ekranlarının gerçek adlarını gösterir; sonradan takılan ekran da listede çıkar.",
             "Slaytlar seyirci ekranında tam ekran görünür; senin ekranında kontroller ve sıradaki slayt bulunur.",
         ]),
         ("tip", "Tek ekranın varsa prova için Canlı Kontrol'de önizlemeyi seç."),
         ("h", "Canlı Kontrol"),
         ("p", "Slaytın altındaki tuşlar seyirci ekranında kullandıklarındır: kalem, fosforlu kalem, lazer, spot ışığı, büyüteç, "
               "silgi ve geri al, kronometre, <b>boş tahta</b>, siyah ve beyaz ekran, dondurma ve altyazı. Doğrudan slaytın üzerine çiz."),
         ("p", "Soldan bir slayta tıklayınca önce sen görürsün, <b>Yayına al</b> deyince seyirci görür. Slaytın üstündeki <b>Slayt 2 / 10</b> "
               "istediğin slayta götürür. Üstteki telefon tuşuyla slaytları telefondan değiştirirsin. Küçük pencerede sığmayan tuşlar <b>⋯</b> menüsündedir."),
         ("p", "Telefondaki <b>Lazer</b> telefonu işaretçi yapar: telefonu hareket ettirdikçe slayttaki nokta da hareket eder. <b>Hassasiyet</b> ne "
               "kadar gideceğini ayarlar, <b>Ortala</b> ortaya getirir. İnternet yoksa noktayı parmağınla sürükle. "
               "Lazer en hızlı, telefonla bilgisayar aynı Wi-Fi'deyken çalışır."),
         ("p", "Slayttaki 3D model telefonda kesik çizgili bir çerçeveyle görünür: çerçevenin içinde parmağını sürükle, model döner."),
         ("h", "Sunarken taşınan nesneler"),
         ("p", "Eşleştirme, sıralama ve boşluk doldurma için: bir nesneyi seç, sağdaki <b>Sunarken taşınabilir</b> düğmesini aç; sağ tıkla da "
               "olur. Sunumda parmakla, kalemle ya da fareyle sürüklenir; açılmayan nesneler yerinde kalır."),
         ("p", "Sunumun kendisi değişmez. Sunumdaki sağ tık menüsünden <b>Nesneleri yerine koy</b> slaydı baştaki hâline getirir."),
         ("h", "Sunum sırasında tuşlar"),
         ("keys", [
             ("→  ·  Page Down  ·  Boşluk", "Sonraki slayt"),
             ("←  ·  Page Up  ·  Backspace", "Önceki slayt"),
             ("Home  ·  End", "İlk ve son slayt"),
             ("B", "Siyah ekran; slaytı geri getirmek için yine B"),
             ("W", "Beyaz ekran; slaytı geri getirmek için yine W"),
             ("D", "Boş tahta; slaytı geri getirmek için yine D"),
             ("H", "Sen başka slaytlara bakarken seyirci ekranını dondurur"),
             ("Esc", "Geçerli slaytı seyirci ekranında yeniden gösterir"),
         ]),
         ("h", "Zamanlayıcılar"),
         ("p", "Canlı Kontrol'de konuşman için kronometreler vardır. Zamanlayıcı araçlarından yeni kronometre ekle. <b>Durdur</b> "
               "süreyi korur, <b>Tur</b> saat çalışırken o anki süreyi not eder, <b>Sıfırla</b> süreyi ve turları temizler."),
         ("p", "Logo menüsündeki <b>Sunum geçmişi</b> yaptığın sunumları listeler."),
     ]},
    {"id": "remote", "title": "Sunum kumandası", "summary": "Kumanda kullanma ve düğmelerinin ne yapacağını seçme.",
     "blocks": [
         ("p", "Çoğu sunum kumandası (clicker) hemen çalışır: Page Down / Page Up, ok tuşları, B, W ya da F5 gönderir ve "
               "Shine Up bunları zaten tanır. Kumandanın USB alıcısını tak; sürücü gerekmez."),
         ("steps", [
             "<b>Ayarlar</b>'ı aç (Ctrl+,) ve <b>Sunum yapma</b>'ya git; <b>Sunum kumandası</b> orada.",
             "Kumandandaki bir düğmeye bas: Shine Up hangi tuşu gönderdiğini ve ne yaptığını gösterir.",
             "İstersen herhangi bir tuşa başka bir işlem ata. <b>Varsayılan tuşlar</b> her zamanki düzeni geri getirir.",
         ]),
         ("tip", "Sunum sırasında kumandanın başlat düğmesi siyah ya da beyaz ekrandan sonra slaytı geri getirir. F5 yine sunumu başlatır."),
     ]},
    {"id": "files", "title": "İçe ve dışa aktarma", "summary": "PowerPoint, Google Slaytlar, PDF ve resimler.",
     "blocks": [
         ("h", "İçe aktarma"),
         ("steps", [
             "<b>Ctrl+Shift+O</b>'ya bas (ya da Ana ekranda <b>PowerPoint / Google Slides / PDF</b>'e tıkla).",
             "Bir <b>.shineup</b> dosyası, <b>.pptx</b> dosyası, PowerPoint olarak indirilmiş bir Google Slaytlar sunumu ya da bir <b>PDF</b> seç.",
             "Shine Up onu yeni bir sunuma çevirir: metinler düzenlenebilir kalır; resimler, şekiller, grafikler ve notlar da gelir.",
         ]),
         ("warn", "Dosyadaki bir yazı tipi bilgisayarında yüklü değilse Windows benzer bir yazı tipi gösterir; satırlar biraz farklı kırılabilir."),
         ("h", "Yazdırma"),
         ("p", "<b>Ctrl+P</b>'ye bas ya da <b>Dışa aktar › Yazdır</b>'ı seç. Önizleme her kâğıdı çıkacağı gibi gösterir."),
         ("list", [
             "<b>Slaytlar</b>: her kâğıtta bir slayt.",
             "<b>Dinleyici</b>: bir kâğıtta 2, 3, 4, 6 ya da 9 slayt. 3 seçilince her slaydın yanında yazı çizgileri olur.",
             "<b>Notlar</b>: üstte slayt, altında konuşmacı notları. Uzun notlar sonraki kâğıtta sürer.",
             "<b>Seçtiğim slaytlar</b> yazdığın numaraları yazdırır, örneğin <b>1-3, 5</b>. <b>Tüm slaytlar</b> atlanan slaytları almaz.",
             "<b>PDF olarak kaydet</b> aynı kâğıtları dosya olarak saklar.",
         ]),
         ("h", "Dışa aktarma"),
         ("list", [
             "<b>Ayarlar › Yedekleme</b>, her sunumun bir kopyasını seçtiğin klasörde (örneğin bir USB bellekte) tutar.",
             "<b>Shine Up dosyası olarak dışa aktar</b> sunumun tamamını resimleri, videoları, müziği ve notlarıyla tek bir <b>.shineup</b> dosyasına koyar. "
             "Shine Up olan başka bir bilgisayarda çift tıklayınca açılır. Parolalı sunum şifreli kalır.",
             "<b>PowerPoint olarak dışa aktar</b> grafikler, videolar, gruplar ve geçişlerle birlikte bir .pptx dosyası kaydeder.",
             "<b>Google Slides için dışa aktar</b> Google için bir .pptx dosyası kaydeder: Google Slaytlar'da <i>Dosya › Slayt içe aktar</i>'ı "
             "seç ya da dosyayı Google Drive'a yükleyip Google Slaytlar ile aç.",
             "<b>PDF olarak dışa aktar</b> her slaytı bir sayfa olarak kaydeder; göndermeye ve yazdırmaya hazırdır. Atlanan slaytlar eklenmez.",
             "<b>Bu slaytı resim olarak (PNG)</b> geçerli slaytı 1920 × 1080 PNG resmi olarak kaydeder.",
         ]),
     ]},
    {"id": "safe", "title": "Kaydetme, kurtarma ve geri dönüşüm kutusu", "summary": "Çalışmalarının nasıl güvende tutulduğu.",
     "blocks": [
         ("list", [
             "<b>Ctrl+S</b> kaydeder. İlk kayıtta sunuma bir ad verirsin.",
             "Her kayıtta bir sürüm saklanır. <b>⋯ → Sürüm geçmişi</b> hepsini gösterir; birini geri yükle ya da kopya olarak aç. Eskiler zamanla seyrelir. "
             "Bu bilgisayarda kalırlar, parolalı sunumda onlar da şifrelenir.",
             "Sen çalışırken Shine Up arka planda bir taslak tutar. Shine Up ya da Windows beklenmedik şekilde kapanırsa, "
             "Shine Up bir sonraki açılışta taslağı geri yüklemeyi önerir (<b>Kurtar</b>). <b>Bir daha gösterme</b> "
             "yalnızca o taslağı bir daha sormaz; diğer taslaklar yine sorulur.",
             "<b>Tüm slaytlar</b>'da silinen sunum <b>geri dönüşüm kutusuna</b> taşınır; oradan geri yükleyebilirsin.",
         ]),
         ("warn", "Geri dönüşüm kutusunu boşaltmak içindeki sunumları kalıcı olarak siler."),
     ]},
    {"id": "settings", "title": "Ayarlar", "summary": "Tema, dil, hesabın ve Shine Up'ın davranışı.",
     "blocks": [
         ("p", "Ayarlar'ı <b>Ctrl+,</b> ile ya da logo menüsünden aç, sonra soldan bir sınıf seç."),
         ("list", [
             "<b>Uygulama teması</b>: açık, koyu ya da cihaza göre (Windows'a uyar).",
             "<b>Dil</b>: Türkçe, İngilizce, Almanca, Fransızca, İspanyolca, İtalyanca, Portekizce ya da Felemenkçe.",
             "<b>Açılış sayfası</b> ve <b>Açılışta son sunumu aç</b>: Shine Up açıldığında ne göreceğin.",
             "<b>Ayarlarda ara</b>: bir kelime yaz, ayar hangi sınıfta olursa olsun bulunur.",
             "<b>Varsayılan slayt rengi</b>: yeni slaytların arka planı.",
             "Düzenleme'deki <b>Slayt boyutu</b>, <b>Yazı tipi</b> ve <b>Yazı boyutu</b>: yeni sunumlar ve yeni metin kutuları bunlarla başlar.",
             "<b>Hesap</b>: Google ile ya da e-postana gelen kodla hesap oluştur veya giriş yap; adın, resmin, çıkış ve hesabı "
             "silmek de burada.",
             "<b>Gizlilik</b>: bu bilgisayarda ne kalsın, telefona ne gitsin; <b>Verilerimi indir</b> de burada.",
             "<b>Shine Up Pro</b>: <b>anahtar kodu</b> buraya yapıştırınca Pro bu bilgisayarda açılır; hesapsız ve internetsiz de çalışır.",
             "<b>Sunum yapma</b> ve <b>Video</b>: sunumdaki düğmeler, slayta dokununca ne olacağı ve videoların nasıl kaydedileceği.",
             "Hakkında'daki <b>Varsayılan ayarlar</b> her şeyi ilk hâline döndürür; dilin ve sunumların kalır.",
             "<b>Animasyonları kullan</b>, <b>Klavye kısayollarını etkinleştir</b>, <b>Silmeden önce onay iste</b> ve "
             "<b>Sekme kapatırken onay iste</b>.",
             "<b>Sunum kumandası</b>: bu yardımdaki <i>Sunum kumandası</i> bölümüne bak.",
         ]),
     ]},
    {"id": "updates", "title": "Güncellemeler ve geri bildirim", "summary": "Yeni sürümleri almak ve düşüncelerini bize iletmek.",
     "blocks": [
         ("p", "Shine Up açılırken yeni sürüm olup olmadığını kontrol eder. Yeni sürüm varsa pencere açılmadan önce "
               "kurulur. Ayarların ve sunumların yerinde kalır. İnternet yoksa Shine Up her zamanki gibi açılır; yavaş bir indirme arkada "
               "sürer ve bir sonraki açılışta kurulur. Süren bir sunum bölünmez."),
         ("list", [
             "Elle kontrol: alt bardaki <b>Yardım</b> › <b>Güncellemeleri kontrol et</b>.",
             "Windows izin isterse güncellemenin kurulması için <b>Evet</b>'i seç.",
             "Windows Güvenliği ya da antivirüs programın indirmeyi durdurursa Shine Up bunun yerine GitHub'daki indirme sayfasını önerir.",
         ]),
         ("h", "Geri bildirim gönder"),
         ("p", "Alt bardaki <b>Yardım</b> › <b>Geri bildirim gönder</b>: 😞'dan 😍'a bir yüz seç ve birkaç kelime yaz. "
               "Her mesajı okuyoruz."),
     ]},
    {"id": "keys", "title": "Klavye kısayolları", "summary": "Tüm kısayollar tek yerde.",
     "blocks": [
         ("p", "Kısayollar Ayarlar › Düzenleme › <b>Klavye kısayollarını etkinleştir</b> ile kapatılabilir."),
         ("h", "Sunumlar ve pencereler"),
         ("keys", [
             ("Ctrl+N", "Sunum oluştur"),
             ("Ctrl+O", "Kayıtlı bir sunumu aç"),
             ("Ctrl+Shift+O", "PowerPoint, Google Slaytlar ya da PDF içe aktar"),
             ("Ctrl+P", "Yazdır"),
             ("Ctrl+S", "Kaydet"),
             ("Ctrl+1", "Ana ekran"),
             ("Ctrl+2", "Tüm slaytlar"),
             ("F5", "Gösteriyi ilk slayttan başlat"),
             ("Shift+F5", "Açık slayttan başlat"),
             ("Ctrl+3", "Canlı Kontrol"),
             ("Ctrl+,", "Ayarlar"),
             ("Ctrl+H", "Yardım"),
             ("Ctrl+Tab  ·  Ctrl+Shift+Tab", "Sonraki / önceki sekme"),
             ("Ctrl+W  ·  Ctrl+Shift+W", "Sekmeyi kapat / diğer sekmeleri kapat"),
             ("Ctrl+Shift+T", "Son kapatılan sekmeyi aç"),
             ("F11", "Tam ekranı aç / kapat"),
         ]),
         ("h", "Düzenleme"),
         ("keys", [
             ("Ctrl+M", "Yeni slayt"),
             ("Ctrl+Z  ·  Ctrl+Y", "Geri al / yinele"),
             ("Ctrl+X  ·  Ctrl+C  ·  Ctrl+V  ·  Ctrl+D", "Kes / kopyala / yapıştır / çoğalt"),
             ("Ctrl+A", "Slayttaki her şeyi seç"),
             ("Delete", "Seçimi sil"),
             ("Ctrl+F", "Tüm yazılar: tek sayfada bul, değiştir ve düzenle"),
             ("Ctrl+B  ·  Ctrl+I  ·  Ctrl+U", "Kalın / italik / altı çizili: işaretli sözcükler ya da bütün yazı"),
             ("Ctrl+G  ·  Ctrl+Shift+G", "Grupla / grubu çöz"),
             ("Shift + sürükle", "Tek eksende taşı"),
             ("Alt + sürükle", "Yapışmadan taşı"),
             ("Ctrl+=  ·  Ctrl+-  ·  Ctrl+0", "Yakınlaştır / uzaklaştır / sığdır"),
             ("Ctrl++  ·  Ctrl+=", "Yazarken: üst simge / alt simge"),
             ("Esc", "Yazmayı bitir, sonra seçimi kaldır"),
         ]),
         ("h", "Sunum sırasında"),
         ("keys", [
             ("→  ·  ←  ·  Page Down  ·  Page Up", "Sonraki / önceki slayt"),
             ("B  ·  W", "Siyah / beyaz ekran (geri dönmek için yine bas)"),
             ("H", "Seyirci ekranını dondur"),
             ("Esc", "Geçerli slaytı yeniden göster"),
             ("S", "İsim çarkını çevir"),
             ("T  ·  +  ·  R", "Geri sayım: durdur / bir dakika ekle / baştan başlat"),
         ]),
     ]},
    {"id": "trouble", "title": "Sorun giderme", "summary": "En sık karşılaşılan sorunların çözümleri.",
     "blocks": [
         ("h", "Kurarken “Windows bilgisayarınızı korudu” uyarısı"),
         ("p", "Shine Up yeni olduğu ve henüz dijital olarak imzalanmadığı için Windows kurulum dosyasında bu uyarıyı gösterebilir. "
               "<b>Ek bilgi</b>'ye, ardından <b>Yine de çalıştır</b>'a tıkla. Shine Up'ı yalnızca GitHub sürümler sayfasından ya da "
               "kendi sitesinden indir."),
         ("h", "Seyirci ekranı boş kalıyor ya da masaüstümü gösteriyor"),
         ("list", [
             "Windows tuşu + P'ye bas ve <b>Genişlet</b>'i seç; <i>Çoğalt</i> seçiliyken iki ekran aynı görüntüyü gösterir.",
             "Canlı Kontrol'de doğru ekranı seyirci ekranı olarak seç.",
             "Ekranı Canlı Kontrol açıldıktan sonra mı taktın? Kısa süre içinde listede görünür.",
         ]),
         ("h", "Tuşlar ya da kumanda bir şey yapmıyor"),
         ("list", [
             "Ayarlar › Düzenleme › <b>Klavye kısayollarını etkinleştir</b> açık mı, kontrol et.",
             "Bir metin kutusuna yazarken yalnızca kaydetme, yazdırma, bulma, yeni slayt ve gösteriyi başlatma tuşları çalışır; diğerleri için önce Esc'ye bas.",
             "Kumanda tuşları yalnızca Canlı Kontrol sayfasında çalışır. Kumandayı Ayarlar › <b>Sunum yapma</b> bölümünde dene.",
         ]),
         ("h", "İçe aktarılan dosya biraz farklı görünüyor"),
         ("p", "Dosyanın kullandığı yazı tiplerini yükle ve dosyayı yeniden içe aktar. Çok karmaşık PowerPoint efektleri sadeleştirilir."),
         ("h", "Güncelleme kurulmadı"),
         ("p", "En yeni kurulum dosyasını GitHub sürümler sayfasından indirip çalıştır; mevcut sürümün üzerine kurulur ve çalışmaların korunur."),
         ("h", "Hâlâ çözemedin mi?"),
         ("p", "Alt bardaki Yardım › <b>Geri bildirim gönder</b> ile bize yaz ya da GitHub'da bir kayıt (issue) aç. "
               "Ne yaptığını ve ne olduğunu anlat."),
     ]},
]

HELP = {"en": EN, "tr": TR}

# The words around the content, in every language the app has.
CHROME = {
    "en": ("Help center", "Guides, shortcuts and answers for Shine Up.", "Search help", "No topic matches your search.",
           "On this page", "Tip", "Note", "Shortcut", "What it does", "Back"),
    "tr": ("Yardım merkezi", "Shine Up için rehberler, kısayollar ve yanıtlar.", "Yardımda ara", "Aramanla eşleşen konu yok.",
           "Bu sayfada", "İpucu", "Not", "Kısayol", "Ne yapar", "Geri"),
}


def sections(language):
    return HELP.get((language or "en")[:2].lower(), EN)


def chrome(language):
    return CHROME.get((language or "en")[:2].lower(), CHROME["en"])
