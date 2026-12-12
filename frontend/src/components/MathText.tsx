import katex from 'katex'

interface MathTextProps {
  text: string
  mode?: 'inline' | 'block'
  className?: string
}

function escapeHtml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

/**
 * Renders Persian/RTL text with inline $...$ and display $$...$$ LaTeX.
 * KaTeX output is wrapped in dir="ltr" so equations never reverse in RTL layout,
 * while the surrounding prose stays in the document's RTL direction.
 */
export function MathText({ text, mode = 'inline', className }: MathTextProps) {
  let result = ''
  let i = 0

  while (i < text.length) {
    // Display math: $$...$$
    if (text[i] === '$' && text[i + 1] === '$') {
      const endIdx = text.indexOf('$$', i + 2)
      if (endIdx !== -1) {
        const mathContent = text.substring(i + 2, endIdx)
        const rendered = katex.renderToString(mathContent, {
          throwOnError: false,
          displayMode: true,
        })
        result += `<div dir="ltr" class="math-block ${escapeHtml(className || '')}">${rendered}</div>`
        i = endIdx + 2
        continue
      }
    }

    // Inline math: $...$ (a single dollar that is not part of $$)
    if (text[i] === '$' && text[i + 1] !== '$') {
      let endIdx = text.indexOf('$', i + 1)
      while (endIdx !== -1 && text[endIdx + 1] === '$') {
        endIdx = text.indexOf('$', endIdx + 1)
      }
      if (endIdx !== -1) {
        const mathContent = text.substring(i + 1, endIdx)
        const rendered = katex.renderToString(mathContent, {
          throwOnError: false,
          displayMode: false,
        })
        result += `<span dir="ltr" class="math-inline ${escapeHtml(className || '')}">${rendered}</span>`
        i = endIdx + 1
        continue
      }
    }

    // A lone dollar with no closing delimiter is plain text.
    if (text[i] === '$') {
      result += '&#36;'
      i += 1
      continue
    }

    // Accumulate the plain-text run up to the next delimiter.
    const nextDollar = text.indexOf('$', i)
    const stop = nextDollar === -1 ? text.length : nextDollar
    result += escapeHtml(text.substring(i, stop))
    i = stop
  }

  return (
    <div
      dir="rtl"
      className={`math-text ${mode === 'block' ? 'math-text-block' : 'math-text-inline'} ${
        className || ''
      }`}
      dangerouslySetInnerHTML={{ __html: result }}
    />
  )
}
