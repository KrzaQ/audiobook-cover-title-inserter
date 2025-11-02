# Audiobook Cover Text Overlay Tool

Adds title and author text to audiobook cover images with intelligent color detection, multiple font choices, flexible positioning, and professional text effects.

## Features

- **Interactive CLI** with beautiful prompts (questionary)
- **Smart color analysis** using WCAG contrast ratios
- **4 professional fonts** included:
  - Montserrat (Modern Sans)
  - Playfair Display (Elegant Serif)
  - Bebas Neue (Bold Display)
  - Raleway (Elegant Sans)
- **Small capitals** text effect
- **Flexible positioning**: title and author can be placed independently
- **Professional text effects**: stroke outline + drop shadow
- **Preview mode**: generates preview before final render
- **Proportional sizing**: text scales based on image dimensions

## Installation

```bash
cd /home/krzaq/scripts/audiobook-covers
uv sync
```

## Usage

### Basic Usage

```bash
uv run python add_audiobook_text.py <image_path> [OPTIONS]
```

**Command-line options:**
- `-t, --title TITLE`: Book title (skip interactive prompt)
- `-a, --author AUTHOR`: Author name (skip interactive prompt)
- `-f, --fill-color COLOR`: Text fill color in hex (e.g., #FFFFFF)
- `-s, --stroke-color COLOR`: Text outline color in hex (e.g., #000000)
- `--font-size PERCENT`: Font size as % of image width (10-30, default: 14)
- `--stroke-width PERCENT`: Stroke width as % of font size (2-12, default: 6)
- `-h, --help`: Show help message

The script will interactively prompt for any options not provided via command-line arguments.

### Examples

**Full interactive mode:**
```bash
uv run python add_audiobook_text.py cover.jpg
```

**With title and author (faster for batch processing):**
```bash
uv run python add_audiobook_text.py cover.jpg --title "Rise of the Wizards" --author "Teufel1987"
```

**With all options specified:**
```bash
uv run python add_audiobook_text.py cover.jpg -t "My Book" -a "Author" \
  --fill-color "#FFFFFF" --stroke-color "#000000" --font-size 14
```

**Larger font:**
```bash
uv run python add_audiobook_text.py cover.jpg -t "Title" -a "Author" --font-size 18
```

**Custom stroke width:**
```bash
uv run python add_audiobook_text.py cover.jpg -t "Title" -a "Author" --stroke-width 8
```

### Interactive Prompts

When not provided via command-line, the script will prompt for:
1. Book title (if not specified with `-t`) - supports `\n` for line breaks
2. Author name (if not specified with `-a`) - supports `\n` for line breaks
3. Font selection (default: **Playfair Display**)
4. Font size (default: **Large 14%**)
5. Title position (default: **bottom**)
6. Author position (default: **below-title**)
7. Text fill color (default: **best contrast suggestion**, shows analyzed WCAG ratios)
8. Text stroke/outline color (default: **best contrast with fill**, analyzes contrast ratios)
9. Stroke/outline width (default: **Thick 6%**)

## Output

- Output file: `input_with_text.jpg` (same resolution as input)

## Multi-Line Text Support

Titles and author names can span multiple lines using `\n` as a line break:

```bash
uv run python add_audiobook_text.py cover.jpg -t "The Lord of\nthe Rings" -a "J.R.R.\nTolkien"
```

Features:
- Lines are centered horizontally
- Line spacing is 2% of font size (very tight)
- Each line uses small capitals independently
- Works for both title and author text

## How It Works

1. **Image Validation**: Checks if image exists and reports dimensions
2. **Fill Color Analysis**: Extracts dominant colors using colorgram.py and calculates WCAG contrast ratios against background
3. **Stroke Color Analysis**: Analyzes colors that contrast well with chosen fill color for visible outline
4. **Text Rendering**: Renders text with small capitals effect (first letter larger, rest 75% size)
5. **Effects**: Adds stroke outline (with automatic trimming) for readability
6. **Composition**: Composites text onto image using Wand (ImageMagick)

## Font Sizing

Font sizes are calculated as a **percentage of image width** for proportional scaling:

- **Title**: Configurable (default 14% of image width)
  - Small: 10% | Medium: 12% | Large: 14% | Extra Large: 16% | Extra Extra Large: 18% | Huge: 20%
  - Can specify any value 10-30% via `--font-size` argument (custom: 4-30%)
- **Author**: 50% of title size
- **Stroke width**: Configurable (default 6% of font size)
  - Thin: 2% | Medium: 4% | Thick: 6% | Extra Thick: 8% | Very Thick: 10%
  - Can specify any value 2-12% via `--stroke-width` argument
- **Small caps rest**: 75% of capital letter size

For a 1024px image with default 14% font size:
- Title capitals: ~143px
- Title small caps: ~107px
- Author capitals: ~71px
- Title stroke: ~9px
- Author stroke: ~4px

## Position Options

### Title Position
- **top**: Near top edge (5% margin)
- **middle**: Centered vertically
- **bottom**: Near bottom edge (5% margin)

### Author Position
- **below-title**: Directly below the title (0.5% spacing)
- **top**: Near top edge (5% margin)
- **bottom**: Near bottom edge (5% margin)

## Color Suggestions

The tool analyzes your image and suggests colors with optimal contrast:

**Fill Color Analysis:**
- Analyzes image background colors
- Suggests colors with best contrast against background
- **WCAG AA**: Contrast ratio ≥ 4.5:1 (recommended for normal text)
- **WCAG A**: Contrast ratio ≥ 3.0:1 (minimum for large text)

**Stroke Color Analysis:**
- Analyzes colors that contrast well with your chosen fill color
- Suggests black, white, and dominant image colors
- Ensures stroke is visible (≥ 3.0:1 contrast with fill recommended)

## Technical Details

- **Language**: Python 3.10+
- **Dependencies**:
  - `wand` - ImageMagick Python bindings
  - `colorgram.py` - Color extraction
  - `questionary` - Interactive prompts
  - `rich` - Terminal formatting
- **Image formats**: All formats supported by ImageMagick (JPG, PNG, etc.)

## Requirements

- ImageMagick must be installed on the system
- WSL2 or Linux environment
- Python 3.10 or higher

## Troubleshooting

### "Missing font" error
Ensure all fonts are in the `fonts/` directory:
```bash
ls fonts/
# Should show: Montserrat-*, PlayfairDisplay-*, BebasNeue-*, Raleway-*
```

### "Image not found" error
Provide the full or relative path to your image file.

### Text too large/small
The script automatically scales text based on image size. For best results, use square images at least 500x500px.

## Examples

### Mystery/Thriller Novel
- Font: Montserrat or Bebas Neue
- Title position: Top
- Author position: Bottom
- Color: White (for dark covers) or Black (for light covers)

### Literary Fiction
- Font: Playfair Display
- Title position: Middle
- Author position: Below-title or Bottom
- Color: Based on suggestion

### Non-fiction
- Font: Raleway or Montserrat
- Title position: Top or Middle
- Author position: Below-title
- Color: High contrast (follow suggestions)

## License

Fonts are from Google Fonts (Open Font License).
Script is for personal use.
