"""Prompt text for every narration, one subpackage per language.

`es/` and `en/` hold one module per insight with the same name as its
narration module in `app/narration/`. Each language's modules are written
on their own, in that language: no text, template or formatting helper is
shared between languages. They only render the data the narration module
already selected; deciding what goes into a prompt happens there, once.
"""
