# Photo Organizer & Duplicate Finder

Sorts photos by EXIF date into year/month folders and finds near-duplicate images using perceptual hashing. CLI tool for batch processing, desktop GUI for interactive use. Non-destructive — copies files, never touches the originals.

![Screenshot](screenshot.png)

Built as a learning project in December 2025. The full story: [The App I Built That I Didn't Need](https://makeandmodify.com/blog/the-app-i-didnt-need)

## Install

```bash
git clone https://github.com/zman-six/photo-organizer.git
cd photo-organizer
pip install -r requirements.txt
```

## Usage

**GUI:**
```bash
python photo_organizer_gui.py
```

**CLI:**
```bash
python find_duplicates.py /path/to/photos /path/to/output
```

The CLI scans the source directory, organizes files by date, then finds duplicates and asks if you want to move them to a trash folder.

**Back up your files before running.** The organizer copies (non-destructive), but the duplicate mover is one-way.
