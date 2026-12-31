export default async ({ p, py, wait }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  const pre = 'from PySide6.QtWidgets import *\nfrom PySide6.QtGui import *\nimport builtins\n', t = [`class H(QSyntaxHighlighter):
    def highlightBlock(self,t): pass
e=QTextEdit(); e.setPlainText('a'); h=H(None); h.setParent(e.document()); r='A',e.document().documentLayout()`,
`class H(QSyntaxHighlighter):
    def highlightBlock(self,t): pass
e=QTextEdit(); e.setPlainText('a'); h=H(None); h.setDocument(e.document()); r='B',e.document().documentLayout()`,
`class H(QSyntaxHighlighter):
    def highlightBlock(self,t): pass
e=QTextEdit(); e.setPlainText('a'); h=QSyntaxHighlighter.__new__(H); h.__init__(None); h.setParent(e.document()); h.setDocument(e.document()); r='C',e.document().documentLayout()`,
`class H(QSyntaxHighlighter):
    def highlightBlock(self,t): pass
e=QTextEdit(); e.setPlainText('a'); h=H(None); h.setParent(e.document()); h.setDocument(e.document()); h.rehighlight(); r='D',e.document().documentLayout()`,
`class H(QSyntaxHighlighter):
    def highlightBlock(self,t): pass
e=QTextEdit(); e.setPlainText('a'); h=H(None); e.x=h; h.editor=e; h.setParent(e.document()); h.setDocument(e.document()); h.rehighlight(); r='E',e.document().documentLayout()`]
  for (const c of t) console.log(await Promise.race([py(pre + c), new Promise(d => setTimeout(() => d('HANG'), 9000))]))
}
