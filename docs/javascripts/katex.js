// Render the math that pymdownx.arithmatex (generic mode) leaves as \( ... \) and \[ ... \].
// In a JavaScript string a lone backslash before ( or [ is dropped, so each is doubled.
document$.subscribe(({ body }) => {
  renderMathInElement(body, {
    delimiters: [
      { left: "\\(", right: "\\)", display: false },
      { left: "\\[", right: "\\]", display: true }
    ]
  });
});
