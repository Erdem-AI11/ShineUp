"""The slide as the audience sees it at this moment, small, for the phone remote: what has not come in yet is not there."""


def seen_key(shown):
    """What the picture of the show's canvas depends on beside the slide itself."""
    return shown.entry_step, tuple(sorted((uid, state[0]) for uid, state in shown.triggered.items()))


def seen_picture(window, shown, width=480):
    """Drawn as it stands once the animation that may be running now is over, on a canvas of the editor's own."""
    canvas = window.page_renderer
    canvas.slide_w, canvas.slide_h = shown.slide_w, shown.slide_h
    canvas.items, canvas.background = shown.items, shown.background
    canvas.background_image, canvas.background_style = shown.background_image, shown.background_style
    try:
        if shown.entry_step is not None:
            canvas.show_entry_step(shown.entry_step)
            canvas.triggered = {uid: [state[0], None] for uid, state in shown.triggered.items()}
        return window.create_slide_image(width, width, canvas)
    finally:
        canvas.clear_entry_sequence()               # the canvas draws every other small picture too
