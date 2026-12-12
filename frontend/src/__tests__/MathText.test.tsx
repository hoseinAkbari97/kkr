import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MathText } from '../components/MathText'

describe('MathText', () => {
  it('renders inline LaTeX inside an LTR container without breaking Persian prose', () => {
    const { container } = render(<MathText text="اگر $x^2$ باشد، پاسخ چیست؟" />)

    expect(screen.getByText(/اگر/)).toBeInTheDocument()
    expect(container.textContent).toContain('اگر')
    expect(container.textContent).toContain('باشد')

    const ltrContainers = container.querySelectorAll('[dir="ltr"]')
    expect(ltrContainers).toHaveLength(1)
    expect(ltrContainers[0]).toHaveClass('math-inline')
    expect(ltrContainers[0].querySelector('.katex')).not.toBeNull()
  })

  it('renders block LaTeX as display math inside an LTR container', () => {
    const { container } = render(
      <MathText text={'نسبت $$\\frac{a}{b}$$ در کسرها مهم است.'} />
    )

    expect(screen.getByText(/نسبت/)).toBeInTheDocument()
    expect(container.textContent).toContain('نسبت')
    expect(container.textContent).toContain('مهم است')

    const block = container.querySelector('[dir="ltr"]')
    expect(block).not.toBeNull()
    expect(block).toHaveClass('math-block')
    expect(block?.querySelector('.katex')).not.toBeNull()
    expect(block?.querySelector('.katex-display')).not.toBeNull()
  })

  it('escapes plain HTML while still rendering math delimiters', () => {
    const { container } = render(<MathText text={'<script>alert(1)</script> $a+b$'} />)

    expect(container.querySelector('script')).toBeNull()
    expect(container.textContent).toContain('<script>alert(1)</script>')
    expect(container.querySelector('[dir="ltr"] .katex')).not.toBeNull()
  })
})
