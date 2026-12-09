import KaTeX from 'katex'

interface MathTextProps {
  text: string
  mode?: 'inline' | 'block'
  className?: string
}

/**
 * Renders Persian/RTL text with inline $...$ and display $$...$$ LaTeX.
 * KaTeX output is wrapped in dir="ltr" so equations never reverse in RTL layout.
 */
export function MathText({ text, mode = 'inline', className }: MathTextProps) {
  let result = ''
  let i = 0

  while (i < text.length) {
    // Check for display math start $$
    if (text[i] === '$' && text[i + 1] === '$') {
      const endIdx = text.indexOf('$$', i + 2)
      if (endIdx !== -1) {
        const mathContent = text.substring(i + 2, endIdx)
        result += `<div dir="ltr" className="math-block ${className || ''}">${KaTeX.renderToString(mathContent, { throwOnError: false })}</div>`
        i = endIdx + 2
        continue
      }
    }
    // Check for inline math start single $ not followed by $
    if (text[i] === '$' && i + 1 < text.length && text[i + 1] !== '$') {
      let closeIdx = text.indexOf('$', i + 1)
      while (closeIdx !== -1) {
        const prevChar = text[closeIdx - 1]
        if (closeIdx + 1 < text.length && text[closeIdx + 1] === '$') {
          closeIdx = text.indexOf('$', closeIdx + 1)
          continue
        }
        if (prevChar === '\\\\') {
          closeIdx = text.indexOf('$', closeIdx + 1)
          continue
        }
        break
      }
      if (closeIdx !== -1) {
        const mathContent = text.substring(i + 1, closeIdx)
        result += `<span dir="ltr" className="math-inline ${className || ''}">${KaTeX.renderToString(mathContent, { throwOnError: false })}</span>`
        i = closeIdx + 1
        continue
      }
    }
    result += text[i]
    i++
  }

  // Return with inline style for the math container
  return (
    <div className="relative whitespace-break-normal" dangerouslySetInnerHTML={{ __html: result }} />
  )
}
