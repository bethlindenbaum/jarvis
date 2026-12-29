# Step 14.8 · Local model placement suggestions

Run `python3 main.py --mode launch`. Try “Could you slide Safari over to my other monitor?” or “Give Safari the right half of the current display.” Check the selected window and measured preview. Press Enter to decline or type y to approve once. Use /undo to preview restoration.

The launcher tries existing commands and local phrase parsing first. For an unmatched short request with a display reference, the fallback sends the typed line and fixed classification instructions with the permitted display label to the locally verified Ollama proposal provider. No window inventory, history, files or saved memories accompany it. No cloud fallback. Slash commands bypass the model.

The model can suggest one placement. The launcher checks the target against the text, checks display and layout, then uses the ordinary window lookup, selection and preview. The model cannot choose an unmentioned window number, grant approval, launch an app, execute a command or undo a change. Current and other are resolved by the Mac helper using the selected window's location. If lookup finds multiple windows, choosing a number still requires separate approval of the preview.

This is a bounded interpreter. It can misread intent or decline unfamiliar wording. Use one explicit app or launcher number and one destination. Prefer /place for exact control. The launcher does not resolve conversational references across turns.

Run `python -m unittest tests.test_desktop_interpret` offline and `python -m benchmarks.mac_interpret` with local Ollama. The latter checks twenty synthetic inputs without invoking window controls.
