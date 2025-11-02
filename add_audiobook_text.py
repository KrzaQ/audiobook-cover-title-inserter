#!/usr/bin/env python3
"""
Audiobook Cover Text Overlay Tool

Adds title and author text to audiobook cover images with intelligent color detection,
multiple font choices, flexible positioning, and professional text effects.

Usage:
    uv run python add_audiobook_text.py <image_path> [--title TITLE] [--author AUTHOR]

The script will interactively prompt for any options not provided via arguments.
"""

import os
import sys
import argparse
from pathlib import Path
from typing import Tuple, List, Dict, Optional
from dataclasses import dataclass

# Third-party imports
from wand.image import Image
from wand.drawing import Drawing
from wand.color import Color as WandColor
import colorgram
import questionary
from rich.console import Console
from rich.table import Table

console = Console()


@dataclass
class TextColor:
    """Represents a color with its contrast ratio"""
    name: str
    hex: str
    contrast_ratio: float


@dataclass
class Position:
    """Represents a text position"""
    gravity: str
    offset_x: int
    offset_y: int


class ColorAnalyzer:
    """Analyzes image colors and suggests optimal text colors"""

    @staticmethod
    def calculate_luminance(r: int, g: int, b: int) -> float:
        """Calculate WCAG relative luminance"""
        def adjust(channel: int) -> float:
            c = channel / 255.0
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

        return 0.2126 * adjust(r) + 0.7152 * adjust(g) + 0.0722 * adjust(b)

    @staticmethod
    def contrast_ratio(lum1: float, lum2: float) -> float:
        """Calculate WCAG contrast ratio"""
        lighter = max(lum1, lum2)
        darker = min(lum1, lum2)
        return (lighter + 0.05) / (darker + 0.05)

    @classmethod
    def analyze_region(cls, image_path: str, region: Optional[Tuple[int, int, int, int]] = None) -> List[TextColor]:
        """
        Analyze a region of the image and suggest text colors.

        Args:
            image_path: Path to the image file
            region: Optional (x, y, width, height) tuple for specific region

        Returns:
            List of TextColor objects sorted by contrast ratio (best first)
        """
        # Extract dominant colors
        if region:
            # For now, analyze the whole image (region cropping would require PIL)
            colors = colorgram.extract(image_path, 5)
        else:
            colors = colorgram.extract(image_path, 5)

        # Calculate average luminance of the image background
        total_lum = 0
        total_proportion = 0
        for color in colors:
            lum = cls.calculate_luminance(color.rgb.r, color.rgb.g, color.rgb.b)
            total_lum += lum * color.proportion
            total_proportion += color.proportion

        avg_lum = total_lum / total_proportion if total_proportion > 0 else 0.5

        # Test white and black
        white_lum = cls.calculate_luminance(255, 255, 255)
        black_lum = cls.calculate_luminance(0, 0, 0)

        white_contrast = cls.contrast_ratio(avg_lum, white_lum)
        black_contrast = cls.contrast_ratio(avg_lum, black_lum)

        suggestions = [
            TextColor("White", "#FFFFFF", white_contrast),
            TextColor("Black", "#000000", black_contrast),
        ]

        # Add custom color suggestions based on dominant colors (inverted)
        for i, color in enumerate(colors[:3]):
            # Suggest complementary colors
            r, g, b = color.rgb.r, color.rgb.g, color.rgb.b
            inv_r, inv_g, inv_b = 255 - r, 255 - g, 255 - b
            inv_lum = cls.calculate_luminance(inv_r, inv_g, inv_b)
            contrast = cls.contrast_ratio(avg_lum, inv_lum)

            if contrast >= 3.0:  # Only suggest if reasonable contrast
                hex_color = f"#{inv_r:02x}{inv_g:02x}{inv_b:02x}"
                suggestions.append(TextColor(f"Complementary {i+1}", hex_color, contrast))

        # Sort by contrast ratio (descending)
        suggestions.sort(key=lambda x: x.contrast_ratio, reverse=True)

        return suggestions

    @classmethod
    def suggest_stroke_colors(cls, fill_color_hex: str, image_path: str) -> List[TextColor]:
        """
        Suggest stroke colors that contrast well with the chosen fill color.

        Args:
            fill_color_hex: The chosen fill color in hex format (e.g., "#FFFFFF")
            image_path: Path to the image file

        Returns:
            List of TextColor objects sorted by contrast ratio with fill color (best first)
        """
        # Parse fill color hex to RGB
        fill_hex = fill_color_hex.lstrip('#')
        fill_r = int(fill_hex[0:2], 16)
        fill_g = int(fill_hex[2:4], 16)
        fill_b = int(fill_hex[4:6], 16)
        fill_lum = cls.calculate_luminance(fill_r, fill_g, fill_b)

        # Test white and black against fill color
        white_lum = cls.calculate_luminance(255, 255, 255)
        black_lum = cls.calculate_luminance(0, 0, 0)

        white_contrast = cls.contrast_ratio(fill_lum, white_lum)
        black_contrast = cls.contrast_ratio(fill_lum, black_lum)

        suggestions = [
            TextColor("Black", "#000000", black_contrast),
            TextColor("White", "#FFFFFF", white_contrast),
        ]

        # Extract dominant colors from image and test against fill
        colors = colorgram.extract(image_path, 5)
        for i, color in enumerate(colors[:3]):
            r, g, b = color.rgb.r, color.rgb.g, color.rgb.b
            color_lum = cls.calculate_luminance(r, g, b)
            contrast = cls.contrast_ratio(fill_lum, color_lum)

            # Only suggest if decent contrast with fill (stroke needs to be visible)
            if contrast >= 2.5:
                hex_color = f"#{r:02x}{g:02x}{b:02x}"
                suggestions.append(TextColor(f"Image Color {i+1}", hex_color, contrast))

        # Sort by contrast ratio (descending) - want high contrast for visible stroke
        suggestions.sort(key=lambda x: x.contrast_ratio, reverse=True)

        return suggestions


class FontManager:
    """Manages font selection and paths"""

    FONTS = {
        "Montserrat (Modern Sans)": {
            "regular": "fonts/Montserrat-Regular.ttf",
            "bold": "fonts/Montserrat-Bold.ttf",
        },
        "Playfair Display (Elegant Serif)": {
            "regular": "fonts/PlayfairDisplay-Regular.ttf",
            "bold": "fonts/PlayfairDisplay-Bold.ttf",
        },
        "Bebas Neue (Bold Display)": {
            "regular": "fonts/BebasNeue-Regular.ttf",
            "bold": "fonts/BebasNeue-Regular.ttf",  # Only one weight
        },
        "Raleway (Elegant Sans)": {
            "regular": "fonts/Raleway-Regular.ttf",
            "bold": "fonts/Raleway-SemiBold.ttf",
        },
    }

    def __init__(self, script_dir: Path):
        self.script_dir = script_dir

    def get_font_path(self, font_name: str, weight: str = "regular") -> Path:
        """Get absolute path to font file"""
        if font_name not in self.FONTS:
            raise ValueError(f"Unknown font: {font_name}")

        relative_path = self.FONTS[font_name][weight]
        return self.script_dir / relative_path

    def verify_fonts(self) -> bool:
        """Verify all fonts exist"""
        for font_family in self.FONTS.values():
            for font_path in font_family.values():
                full_path = self.script_dir / font_path
                if not full_path.exists():
                    console.print(f"[red]Missing font: {full_path}[/red]")
                    return False
        return True


class TextRenderer:
    """Handles text rendering with effects"""

    @staticmethod
    def trim_vertical_space(img: Image) -> Image:
        """
        Trim transparent space from all edges of image using Wand's optimized trim().
        Returns a new image with tight bounds.
        """
        if img is None or img.width == 0 or img.height == 0:
            return img

        # Clone and trim transparent edges (much faster than pixel-by-pixel)
        trimmed = img.clone()
        trimmed.trim(color=WandColor('transparent'))
        return trimmed

    @staticmethod
    def render_small_caps(
        text: str,
        first_letter_size: int,
        rest_size: int,
        font_path: str,
        color: str,
        stroke_color: str = "#000000",
        stroke_width: int = 3
    ) -> Image:
        """
        Render text in small capitals style.

        Uppercase characters in input → rendered at first_letter_size (100%)
        Lowercase characters in input → converted to uppercase, rendered at rest_size (75%)
        Supports multi-line text with \\n line breaks

        Args:
            text: Text to render (preserves case from input, supports \\n for line breaks)
            first_letter_size: Font size for uppercase characters
            rest_size: Font size for small caps (typically 75% of first_letter_size)
            font_path: Path to font file
            color: Fill color
            stroke_color: Outline color
            stroke_width: Outline width in pixels

        Returns:
            Wand Image object with rendered text
        """
        if not text:
            return None

        # Handle multi-line text (split by \n)
        if '\n' in text:
            lines = text.split('\n')
            # Render each line separately
            line_images = []
            for line in lines:
                if line.strip():  # Skip empty lines
                    line_img = TextRenderer.render_small_caps(
                        line, first_letter_size, rest_size, font_path,
                        color, stroke_color, stroke_width
                    )
                    # Trim vertical space from each line for tight spacing
                    line_img = TextRenderer.trim_vertical_space(line_img)
                    line_images.append(line_img)

            if not line_images:
                return None

            # Calculate total dimensions
            max_width = max(img.width for img in line_images)
            line_spacing = int(first_letter_size * 0.02)  # 2% of font size for line spacing
            total_height = sum(img.height for img in line_images) + (line_spacing * (len(line_images) - 1))

            # Create combined image
            result = Image(width=max_width, height=total_height, background=WandColor('transparent'))

            # Composite each line
            y_offset = 0
            for line_img in line_images:
                # Center each line horizontally
                x_offset = (max_width - line_img.width) // 2
                result.composite(line_img, left=x_offset, top=y_offset)
                y_offset += line_img.height + line_spacing
                line_img.close()

            return result

        # Process each character to determine size and converted character
        char_data = []
        for char in text:
            if char == ' ':
                char_data.append({'char': ' ', 'size': first_letter_size, 'is_space': True})
            elif char.isupper():
                char_data.append({'char': char, 'size': first_letter_size, 'is_space': False})
            else:  # lowercase
                char_data.append({'char': char.upper(), 'size': rest_size, 'is_space': False})

        # Measure all characters and calculate total dimensions
        with Image(width=1, height=1, background=WandColor('transparent')) as temp_img:
            with Drawing() as draw:
                draw.font = font_path
                draw.fill_color = WandColor(color)
                draw.stroke_color = WandColor(stroke_color)
                draw.stroke_width = stroke_width

                total_width = stroke_width * 4  # Padding
                max_height = 0
                max_ascender = 0
                max_descender = 0

                # Measure each character
                for data in char_data:
                    if data['is_space']:
                        # Add space width (use 'n' as reference for spacing)
                        draw.font_size = data['size']
                        space_metrics = draw.get_font_metrics(temp_img, 'n')
                        data['width'] = int(space_metrics.text_width * 0.5)
                        data['height'] = 0
                        data['ascender'] = 0
                        data['descender'] = 0
                    else:
                        draw.font_size = data['size']
                        metrics = draw.get_font_metrics(temp_img, data['char'])
                        data['width'] = int(metrics.text_width)
                        data['height'] = int(metrics.text_height)
                        data['ascender'] = int(metrics.ascender)
                        data['descender'] = abs(int(metrics.descender))

                        max_ascender = max(max_ascender, data['ascender'])
                        max_descender = max(max_descender, data['descender'])
                        max_height = max(max_height, data['height'])

                    total_width += data['width']

                # Calculate canvas height based on maximum ascender and descender
                total_height = max_ascender + max_descender + stroke_width * 4

        # Create the actual image with transparency
        result = Image(width=total_width, height=total_height, background=WandColor('transparent'))

        # Two-pass rendering: outline first, then fill on top
        # This prevents the stroke from covering the fill color

        # PASS 1: Draw outline only (stroke, no fill)
        with Drawing() as draw:
            draw.font = font_path
            draw.fill_color = WandColor('transparent')  # No fill on outline pass
            draw.stroke_color = WandColor(stroke_color)
            draw.stroke_width = stroke_width
            draw.text_antialias = True

            x_offset = stroke_width * 2
            baseline_y = max_ascender + stroke_width * 2

            for data in char_data:
                if not data['is_space']:
                    draw.font_size = data['size']
                    draw.text(x_offset, baseline_y, data['char'])
                x_offset += data['width']

            draw(result)

        # PASS 2: Draw fill only (no stroke)
        with Drawing() as draw:
            draw.font = font_path
            draw.fill_color = WandColor(color)
            draw.stroke_color = WandColor('transparent')  # No stroke on fill pass
            draw.stroke_width = 0
            draw.text_antialias = True

            x_offset = stroke_width * 2
            baseline_y = max_ascender + stroke_width * 2

            for data in char_data:
                if not data['is_space']:
                    draw.font_size = data['size']
                    draw.text(x_offset, baseline_y, data['char'])
                x_offset += data['width']

            draw(result)

        return result

    @staticmethod
    def add_shadow(img: Image, opacity: float = 0.8, sigma: float = 3, x: int = 3, y: int = 3) -> Image:
        """Add drop shadow to image"""
        # Clone the image
        with img.clone() as shadow:
            # Create shadow effect
            shadow.background_color = WandColor('black')
            shadow.shadow(alpha=opacity * 100, sigma=sigma, x=x, y=y)
            return shadow


class PositionCalculator:
    """Calculates text positions on image"""

    @staticmethod
    def calculate_position(
        image_width: int,
        image_height: int,
        position_type: str,
        text_height: int,
        margin_percent: float = 0.05
    ) -> Position:
        """
        Calculate position for text placement.

        Args:
            image_width: Image width in pixels
            image_height: Image height in pixels
            position_type: "top", "middle", or "bottom"
            text_height: Height of the text image
            margin_percent: Margin as percentage of image height

        Returns:
            Position object with gravity and offsets
        """
        margin = int(image_height * margin_percent)

        if position_type == "top":
            return Position(gravity="north", offset_x=0, offset_y=margin)
        elif position_type == "middle":
            return Position(gravity="center", offset_x=0, offset_y=0)
        elif position_type == "bottom":
            return Position(gravity="south", offset_x=0, offset_y=margin)
        else:
            raise ValueError(f"Unknown position type: {position_type}")


class AudiobookCoverProcessor:
    """Main processor for adding text to audiobook covers"""

    def __init__(self, script_dir: Path):
        self.script_dir = script_dir
        self.font_manager = FontManager(script_dir)

    def validate_image(self, image_path: str) -> Tuple[int, int]:
        """Validate image and return dimensions"""
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")

        with Image(filename=image_path) as img:
            width = img.width
            height = img.height

        if width < 300 or height < 300:
            console.print(f"[yellow]Warning: Image is very small ({width}x{height})[/yellow]")

        if width != height:
            console.print(f"[yellow]Note: Image is not square ({width}x{height})[/yellow]")

        return width, height

    def process_image(
        self,
        input_path: str,
        title: str,
        author: str,
        title_position: str,
        author_position: str,
        fill_color: str,
        font_name: str,
        output_path: Optional[str] = None,
        preview: bool = False,
        stroke_color: str = '#000000',
        font_size_percent: int = 8,
        stroke_width_percent: int = 6
    ) -> str:
        """
        Process the image and add text overlay.

        Args:
            input_path: Path to input image
            title: Title text
            author: Author text
            title_position: "top", "middle", or "bottom"
            author_position: "top", "below-title", or "bottom"
            fill_color: Text fill color (hex)
            font_name: Font family name
            output_path: Optional output path (defaults to input_with_text.jpg)
            preview: If True, generate smaller preview
            stroke_color: Text outline/stroke color (hex)

        Returns:
            Path to output file
        """
        # Determine output path
        if output_path is None:
            base = Path(input_path)
            suffix = "_preview" if preview else "_with_text"
            output_path = str(base.parent / f"{base.stem}{suffix}{base.suffix}")

        # Load the base image
        with Image(filename=input_path) as img:
            img_width = img.width
            img_height = img.height

            # Scale for preview
            if preview:
                scale_factor = 400 / max(img_width, img_height)
                img.resize(int(img_width * scale_factor), int(img_height * scale_factor))
                img_width = img.width
                img_height = img.height

            # Calculate font sizes proportional to image
            # Use user-specified font size percentage (default 8%)
            title_font_size = int(img_width * (font_size_percent / 100.0))
            author_font_size = int(title_font_size * 0.5)

            # For small caps, the "rest" is 75% of first letter size
            title_rest_size = int(title_font_size * 0.75)
            author_rest_size = int(author_font_size * 0.75)

            # Calculate stroke width proportional to font size (not fixed)
            # Default 6% of font size gives good outline for readability
            # With two-pass rendering, the stroke doesn't cover the fill anymore
            title_stroke_width = max(2, int(title_font_size * (stroke_width_percent / 100.0)))
            author_stroke_width = max(2, int(author_font_size * (stroke_width_percent / 100.0)))

            # Get font paths
            title_font_path = str(self.font_manager.get_font_path(font_name, "bold"))
            author_font_path = str(self.font_manager.get_font_path(font_name, "regular"))

            # Render title with small caps
            console.print("[cyan]Rendering title text...[/cyan]")
            title_img = TextRenderer.render_small_caps(
                title,
                first_letter_size=title_font_size,
                rest_size=title_rest_size,
                font_path=title_font_path,
                color=fill_color,
                stroke_color=stroke_color,
                stroke_width=title_stroke_width
            )
            # Trim vertical space for tight layout
            title_img = TextRenderer.trim_vertical_space(title_img)

            # Render author with small caps
            console.print("[cyan]Rendering author text...[/cyan]")
            author_img = TextRenderer.render_small_caps(
                author,
                first_letter_size=author_font_size,
                rest_size=author_rest_size,
                font_path=author_font_path,
                color=fill_color,
                stroke_color=stroke_color,
                stroke_width=author_stroke_width  # Proportional to author font size
            )
            # Trim vertical space for tight layout
            author_img = TextRenderer.trim_vertical_space(author_img)

            # Calculate positions
            title_pos = PositionCalculator.calculate_position(
                img_width, img_height, title_position, title_img.height
            )

            # For author position "below-title", we need to calculate offset from title
            if author_position == "below-title":
                # Place author below title
                spacing = int(img_height * 0.005)
                if title_position == "top":
                    author_offset_y = title_pos.offset_y + title_img.height + spacing
                    author_pos = Position(gravity="north", offset_x=0, offset_y=author_offset_y)
                elif title_position == "middle":
                    # Below middle: push down from center by half title height + spacing + half author height
                    author_offset_y = (title_img.height // 2) + spacing + (author_img.height // 2)
                    author_pos = Position(gravity="center", offset_x=0, offset_y=author_offset_y)
                else:  # bottom
                    # Place author BELOW title (both stacked at bottom)
                    # Stack them as a unit: title above, author below
                    # For south gravity: offset is from bottom edge to element's bottom
                    # Author is at the bottom of the stack, so it gets the base margin
                    author_offset_y = title_pos.offset_y
                    # Title is above author, so its bottom = author top - spacing
                    # Title offset = img_height - (author_top - spacing)
                    #              = img_height - ((img_height - author_offset_y - author_height) - spacing)
                    #              = author_offset_y + author_img.height + spacing
                    title_offset_y = title_pos.offset_y + author_img.height + spacing
                    # Update title position
                    title_pos = Position(gravity="south", offset_x=0, offset_y=title_offset_y)
                    author_pos = Position(gravity="south", offset_x=0, offset_y=author_offset_y)
            else:
                author_pos = PositionCalculator.calculate_position(
                    img_width, img_height, author_position, author_img.height
                )

            # Calculate actual top positions for debugging
            title_top = title_pos.offset_y if title_pos.gravity == "north" else \
                       (img_height - title_img.height - title_pos.offset_y if title_pos.gravity == "south" else \
                        (img_height - title_img.height) // 2 + title_pos.offset_y)

            author_top = author_pos.offset_y if author_pos.gravity == "north" else \
                        (img_height - author_img.height - author_pos.offset_y if author_pos.gravity == "south" else \
                         (img_height - author_img.height) // 2 + author_pos.offset_y)

            # Debug output
            title_bottom = title_top + title_img.height
            author_bottom = author_top + author_img.height

            # Calculate gap correctly based on which is above which
            if author_top < title_top:  # Author above title
                gap = title_top - author_bottom
                gap_desc = f"Gap (author below → title above): {gap}px"
            else:  # Title above author
                gap = author_top - title_bottom
                gap_desc = f"Gap (title below → author above): {gap}px"

            console.print("[yellow]─── DEBUG: Positioning Info ───[/yellow]")
            console.print(f"[yellow]Image: {img_width}x{img_height}px (middle at y={img_height//2})[/yellow]")
            console.print(f"[yellow]Title image: {title_img.width}x{title_img.height}px[/yellow]")
            console.print(f"[yellow]Author image: {author_img.width}x{author_img.height}px[/yellow]")
            console.print(f"[yellow]Title: gravity={title_pos.gravity}, offset_y={title_pos.offset_y}px[/yellow]")
            console.print(f"[yellow]  → placed at top=y{title_top}, bottom=y{title_bottom}[/yellow]")
            console.print(f"[yellow]Author: gravity={author_pos.gravity}, offset_y={author_pos.offset_y}px[/yellow]")
            console.print(f"[yellow]  → placed at top=y{author_top}, bottom=y{author_bottom}[/yellow]")
            console.print(f"[yellow]{gap_desc}[/yellow]")

            # Check for actual overlap (both conditions must be true)
            if title_top < author_bottom and author_top < title_bottom:
                overlap = min(author_bottom, title_bottom) - max(author_top, title_top)
                console.print(f"[red]WARNING: Elements overlap by {overlap}px![/red]")

            console.print("[yellow]───────────────────────────────[/yellow]\n")

            # Composite title onto image
            console.print("[cyan]Compositing title...[/cyan]")
            img.composite(
                title_img,
                left=(img_width - title_img.width) // 2 + title_pos.offset_x,
                top=title_top
            )

            # Composite author onto image
            console.print("[cyan]Compositing author...[/cyan]")
            img.composite(
                author_img,
                left=(img_width - author_img.width) // 2 + author_pos.offset_x,
                top=author_top
            )

            # Save result
            console.print(f"[cyan]Saving to {output_path}...[/cyan]")
            img.save(filename=output_path)

            # Clean up
            title_img.close()
            author_img.close()

        return output_path


def interactive_mode(processor: AudiobookCoverProcessor, image_path: str,
                    title: Optional[str] = None, author: Optional[str] = None,
                    fill_color: Optional[str] = None, stroke_color: Optional[str] = None,
                    font_size_percent: Optional[int] = None, stroke_width_percent: Optional[int] = None):
    """Run interactive mode with prompts"""
    console.print("\n[bold cyan]Audiobook Cover Text Overlay Tool[/bold cyan]\n")

    # Validate image
    try:
        width, height = processor.validate_image(image_path)
        console.print(f"[green]Image loaded: {width}x{height}px[/green]\n")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)

    # Get title (skip if provided via argument)
    title_from_arg = title is not None
    if title is None:
        title = questionary.text(
            "Enter book title:",
            validate=lambda x: len(x) > 0
        ).ask()

        if title is None:
            sys.exit(0)

    # Replace literal \n with actual newlines
    if title:
        title = title.replace('\\n', '\n')

    # Show title if provided via argument (not interactive)
    if title_from_arg:
        console.print(f"[cyan]Title:[/cyan] {title}")

    # Get author (skip if provided via argument)
    author_from_arg = author is not None
    if author is None:
        author = questionary.text(
            "Enter author name:",
            validate=lambda x: len(x) > 0
        ).ask()

        if author is None:
            sys.exit(0)

    # Replace literal \n with actual newlines
    if author:
        author = author.replace('\\n', '\n')

    # Show author if provided via argument (not interactive)
    if author_from_arg:
        console.print(f"[cyan]Author:[/cyan] {author}")

    # Font selection
    font_name = questionary.select(
        "Choose font:",
        choices=list(FontManager.FONTS.keys()),
        default="Playfair Display (Elegant Serif)"
    ).ask()

    if font_name is None:
        sys.exit(0)

    # Font size selection (skip if provided via argument)
    if font_size_percent is None:
        size_choice = questionary.select(
            "Choose font size:",
            choices=[
                "Small (10% of image width)",
                "Medium (12% of image width)",
                "Large (14% of image width) [default]",
                "Extra Large (16% of image width)",
                "Extra Extra Large (18% of image width)",
                "Huge (20% of image width)",
                "Custom percentage"
            ],
            default="Large (14% of image width) [default]"
        ).ask()

        if size_choice is None:
            sys.exit(0)

        if "Small" in size_choice:
            font_size_percent = 10
        elif "Medium" in size_choice:
            font_size_percent = 12
        elif "Large" in size_choice and "Extra" not in size_choice:
            font_size_percent = 14
        elif "Extra Extra Large" in size_choice:
            font_size_percent = 18
        elif "Extra Large" in size_choice:
            font_size_percent = 16
        elif "Huge" in size_choice:
            font_size_percent = 20
        else:  # Custom
            custom_size = questionary.text(
                "Enter font size percentage (4-30):",
                validate=lambda x: x.isdigit() and 4 <= int(x) <= 30
            ).ask()
            if custom_size is None:
                sys.exit(0)
            font_size_percent = int(custom_size)
    else:
        console.print(f"[cyan]Font size:[/cyan] {font_size_percent}% of image width")

    # Position selections
    title_position = questionary.select(
        "Title position:",
        choices=["top", "middle", "bottom"],
        default="bottom"
    ).ask()

    if title_position is None:
        sys.exit(0)

    author_position = questionary.select(
        "Author position:",
        choices=["below-title", "top", "bottom"],
        default="below-title"
    ).ask()

    if author_position is None:
        sys.exit(0)

    # Color analysis and selection (skip if provided via argument)
    if fill_color is None:
        console.print("\n[cyan]Analyzing image colors...[/cyan]")
        color_suggestions = ColorAnalyzer.analyze_region(image_path)

        # Display color suggestions
        table = Table(title="Suggested Text Fill Colors (by contrast ratio)")
        table.add_column("Color", style="cyan")
        table.add_column("Hex", style="magenta")
        table.add_column("Contrast Ratio", style="green")
        table.add_column("WCAG", style="yellow")

        for suggestion in color_suggestions[:5]:
            wcag = "AA ✓" if suggestion.contrast_ratio >= 4.5 else ("A ✓" if suggestion.contrast_ratio >= 3.0 else "✗")
            table.add_row(
                suggestion.name,
                suggestion.hex,
                f"{suggestion.contrast_ratio:.2f}:1",
                wcag
            )

        console.print(table)
        console.print()

        # Let user choose color
        color_choices = [f"{s.name} ({s.hex})" for s in color_suggestions[:5]]
        color_choices.append("Custom color (enter hex)")

        # Find first complementary color as default, fallback to first choice
        default_choice = next((c for c in color_choices if "Complementary" in c), color_choices[0])

        color_choice = questionary.select(
            "Choose text fill color:",
            choices=color_choices,
            default=default_choice  # Default to first complementary suggestion
        ).ask()

        if color_choice is None:
            sys.exit(0)

        if "Custom" in color_choice:
            fill_color = questionary.text(
                "Enter hex color (e.g., #FFFFFF):",
                validate=lambda x: len(x) == 7 and x.startswith("#")
            ).ask()
            if fill_color is None:
                sys.exit(0)
        else:
            # Extract hex from choice
            fill_color = color_choice.split("(")[1].rstrip(")")
    else:
        console.print(f"[cyan]Fill color:[/cyan] {fill_color}")

    # Stroke color selection (skip if provided via argument)
    if stroke_color is None:
        console.print("\n[cyan]Analyzing stroke colors (contrast with fill)...[/cyan]")
        stroke_suggestions = ColorAnalyzer.suggest_stroke_colors(fill_color, image_path)

        # Display stroke color suggestions
        table = Table(title=f"Suggested Stroke Colors (contrast with fill {fill_color})")
        table.add_column("Color", style="cyan")
        table.add_column("Hex", style="magenta")
        table.add_column("Contrast vs Fill", style="green")
        table.add_column("Visible", style="yellow")

        for suggestion in stroke_suggestions[:5]:
            visibility = "Yes ✓" if suggestion.contrast_ratio >= 3.0 else "Weak"
            table.add_row(
                suggestion.name,
                suggestion.hex,
                f"{suggestion.contrast_ratio:.2f}:1",
                visibility
            )

        console.print(table)
        console.print()

        # Let user choose stroke color
        stroke_choices = [f"{s.name} ({s.hex})" for s in stroke_suggestions[:5]]
        stroke_choices.append("Same as fill color")
        stroke_choices.append("Custom color (enter hex)")

        # Find best contrast as default
        default_stroke = stroke_choices[0]  # First suggestion has best contrast

        stroke_choice = questionary.select(
            "Choose stroke/outline color:",
            choices=stroke_choices,
            default=default_stroke
        ).ask()

        if stroke_choice is None:
            sys.exit(0)

        if "Same as fill" in stroke_choice:
            stroke_color = fill_color
        elif "Custom" in stroke_choice:
            stroke_color = questionary.text(
                "Enter hex color (e.g., #000000):",
                validate=lambda x: len(x) == 7 and x.startswith("#")
            ).ask()
            if stroke_color is None:
                sys.exit(0)
        else:
            # Extract hex from choice
            stroke_color = stroke_choice.split("(")[1].rstrip(")")
    else:
        console.print(f"[cyan]Stroke color:[/cyan] {stroke_color}")

    # Stroke width selection (skip if provided via argument)
    if stroke_width_percent is None:
        width_choice = questionary.select(
            "Choose stroke/outline width:",
            choices=[
                "Thin (2% of font size)",
                "Medium (4% of font size)",
                "Thick (6% of font size) [default]",
                "Extra Thick (8% of font size)",
                "Very Thick (10% of font size)",
                "Custom percentage"
            ],
            default="Thick (6% of font size) [default]"
        ).ask()

        if width_choice is None:
            sys.exit(0)

        if "Thin" in width_choice:
            stroke_width_percent = 2
        elif "Medium" in width_choice:
            stroke_width_percent = 4
        elif "Thick" in width_choice and "Extra" not in width_choice and "Very" not in width_choice:
            stroke_width_percent = 6
        elif "Extra Thick" in width_choice:
            stroke_width_percent = 8
        elif "Very Thick" in width_choice:
            stroke_width_percent = 10
        else:  # Custom
            custom_width = questionary.text(
                "Enter stroke width percentage (2-12):",
                validate=lambda x: x.isdigit() and 2 <= int(x) <= 12
            ).ask()
            if custom_width is None:
                sys.exit(0)
            stroke_width_percent = int(custom_width)
    else:
        console.print(f"[cyan]Stroke width:[/cyan] {stroke_width_percent}% of font size")

    # Generate final image
    console.print("\n[cyan]Generating image...[/cyan]")
    output_path = processor.process_image(
        image_path,
        title,
        author,
        title_position,
        author_position,
        fill_color,
        font_name,
        preview=False,
        stroke_color=stroke_color,
        font_size_percent=font_size_percent,
        stroke_width_percent=stroke_width_percent
    )

    console.print(f"\n[bold green]✓ Done! Output saved to:[/bold green]")
    console.print(f"[green]{output_path}[/green]\n")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Add title and author text to audiobook cover images",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s cover.jpg
  %(prog)s cover.jpg --title "Rise of the Wizards" --author "Teufel1987"
  %(prog)s cover.jpg -t "My Book" -a "Author Name"
  %(prog)s cover.jpg -t "Title" -a "Author" --fill-color "#FFFFFF" --stroke-color "#000000"
        """
    )
    parser.add_argument('image_path', help='Path to the cover image')
    parser.add_argument('-t', '--title', help='Book title (interactive prompt if not provided)')
    parser.add_argument('-a', '--author', help='Author name (interactive prompt if not provided)')
    parser.add_argument('-f', '--fill-color', help='Text fill color in hex format (e.g., #FFFFFF for white)')
    parser.add_argument('-s', '--stroke-color', help='Text outline/stroke color in hex format (e.g., #000000 for black)')
    parser.add_argument('--font-size', type=int, help='Font size as percentage of image width (10-30, default: 14)', choices=range(10, 31))
    parser.add_argument('--stroke-width', type=int, help='Stroke width as percentage of font size (2-12, default: 6)', choices=range(2, 13))

    args = parser.parse_args()

    image_path = args.image_path
    script_dir = Path(__file__).parent

    # Initialize processor
    processor = AudiobookCoverProcessor(script_dir)

    # Verify fonts
    if not processor.font_manager.verify_fonts():
        console.print("[red]Error: Some fonts are missing. Please check the fonts/ directory.[/red]")
        sys.exit(1)

    # Run interactive mode
    try:
        interactive_mode(processor, image_path, title=args.title, author=args.author,
                        fill_color=args.fill_color, stroke_color=args.stroke_color,
                        font_size_percent=args.font_size, stroke_width_percent=args.stroke_width)
    except KeyboardInterrupt:
        console.print("\n[yellow]Cancelled by user.[/yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[red]Error: {e}[/red]")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
