# video-generator
A Python-based video generator toolkit featuring customizable animations, code windows, lower thirds, timers, and text effects. Includes a graphical interface for easy configuration and MP4 rendering.


# Video Generator

A modular, Python-based video generation application designed to create animated visual elements and reusable video assets through a simple graphical user interface. The project provides multiple built-in generators, allowing users to produce professional-looking animations without manually editing every frame or working with complex video-editing software.

## Overview

Video Generator is built around a dynamic plugin-style architecture. Instead of having every animation hardcoded into one application, each generator operates as an independent Python module with its own settings, configuration options, and rendering logic.

The main application automatically discovers available generators inside the `generators/` directory, loads their configuration, and dynamically builds the corresponding interface. This makes the application modular and expandable: new generators can be added without modifying the main application.

## Features

### Dynamic Generator System
- Automatically discovers Python generators.
- Independent configuration for every generator.
- Dynamically generated settings interface.
- Reload functionality for detecting new generators.
- Extensible architecture for future additions.

### Built-in Generators

**1. Code Window Generator**

Creates animated, macOS-inspired code editor windows. It can display source code with customizable window titles, syntax presentation, font sizes, highlighting, and typing speed. Useful for programming showcases, tutorials, and developer-focused video content.

**2. Animated Text Generator**

Creates animated titles, captions, and text elements with several animation styles, including:
- Typewriter effect.
- Fade animations.
- Slide-up transitions.
- Pop animations.
- Word-by-word text appearance.

**3. Lower Third Generator**

Generates animated lower-third name tags for videos. Supports customizable names, subtitles, accent colors, transparency, and entrance and exit animations. Suitable for introductions, interviews, presentations, and creator videos.

**4. Font Showcase Generator**

Creates font showcase videos by displaying text in installed system fonts. Useful for comparing typography and presenting different font styles.

**5. Countdown / Timer Generator**

Generates animated countdown and



### Creating Custom Generators

To create a custom module, add a `.py` file inside the `generators/` directory. Each module must contain three required components:

- `NAME`: The generator's display name.
- `SETTINGS`: A dictionary defining GUI fields, their types, labels and default values.
- `run(settings)`: The main function that handles generation and rendering.

Supported setting types: `str`, `path`, `color`, `int`, `float`, `bool`, and `choice` (requires a `choices` list).

Optional settings include `group`, `help`, `min`, `max`, `step`, `mode`, and `filetypes`.

The application automatically discovers and loads new `.py` files, builds the GUI from `SETTINGS`, and passes validated user inputs to `run(settings)`. Shared rendering utilities are available through `generators/_common.py`.
