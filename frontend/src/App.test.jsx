import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { LiftForm } from './App'

function fillForm({ exercise, weight, bodyweight }) {
  fireEvent.change(screen.getByLabelText('Exercise'), { target: { value: exercise } })
  fireEvent.change(screen.getByLabelText('Weight (kg)'), { target: { value: weight } })
  if (bodyweight !== undefined) {
    fireEvent.change(screen.getByLabelText('Bodyweight (kg)'), { target: { value: bodyweight } })
  }
}

describe('LiftForm world-record cap', () => {
  it('accepts a weight just under the cap', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'deadlift', weight: '507' })

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeEnabled()
  })

  it('applies the cap per exercise — 400kg bench gets the record message', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'bench', weight: '400' })

    expect(screen.getByRole('alert')).toHaveTextContent(/really\?/i)
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeDisabled()
  })
})

describe('LiftForm bodyweight cap', () => {
  it('accepts a bodyweight at the cap', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'deadlift', weight: '100', bodyweight: '640' })

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeEnabled()
  })

  it.each([
    ['700', /are you a car\?/i],
    ['5000', /are you a truck\?/i],
    ['50000', /merkava mk4 barak/i],
    ['9239123', /ton 618/i],
  ])('blocks and asks the right question for a %skg bodyweight', (bodyweight, expected) => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'deadlift', weight: '100', bodyweight })

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent(expected)
    expect(alert).toHaveTextContent(/capped at 640 kg/i)
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeDisabled()
  })
})

describe('LiftForm 70,000kg easter egg', () => {
  let assignSpy
  beforeEach(() => {
    assignSpy = vi.fn()
    const original = window.location
    Object.defineProperty(window, 'location', {
      value: { ...original, assign: assignSpy },
      writable: true,
      configurable: true,
    })
  })

  it.each([
    ['weight', { exercise: 'deadlift', weight: '70000', bodyweight: '85' }],
    ['bodyweight', { exercise: 'deadlift', weight: '100', bodyweight: '70000' }],
  ])('redirects on submit when %s is exactly 70,000kg', (_field, values) => {
    const onResult = vi.fn()
    render(<LiftForm username="tester" onResult={onResult} />)
    fillForm(values)
    fireEvent.change(screen.getByLabelText('Reps (1–20)'), { target: { value: '1' } })

    const button = screen.getByRole('button', { name: /get my rank/i })
    expect(button).toBeEnabled()
    fireEvent.click(button)

    expect(assignSpy).toHaveBeenCalledWith('https://www.youtube.com/watch?v=U_nofc462QI')
    expect(onResult).not.toHaveBeenCalled()
  })

  it('does not fire for a near miss', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'deadlift', weight: '70001', bodyweight: '85' })

    expect(screen.getByRole('button', { name: /get my rank/i })).toBeDisabled()
    expect(assignSpy).not.toHaveBeenCalled()
  })
})

describe('LiftForm absurd-weight prompts', () => {
  it.each([
    ['600', /are you a car\?/i],
    ['5000', /are you a truck\?/i],
    ['50000', /merkava mk4 barak/i],
    ['200000', /ton 618/i],
  ])('asks the right question for a %skg deadlift', (weight, expected) => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'deadlift', weight })

    expect(screen.getByRole('alert')).toHaveTextContent(expected)
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeDisabled()
  })
})

describe('LiftForm total', () => {
  function fillTotal(weight) {
    fireEvent.change(screen.getByLabelText('Exercise'), { target: { value: 'total' } })
    fireEvent.change(screen.getByLabelText('Total (kg)'), { target: { value: weight } })
  }

  it('renames the weight field and drops the reps input', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Exercise'), { target: { value: 'total' } })

    expect(screen.getByLabelText('Total (kg)')).toBeInTheDocument()
    expect(screen.queryByLabelText('Reps (1–20)')).not.toBeInTheDocument()
  })

  it('takes a tonne-plus total under the record with no absurd prompt', () => {
    // RND-027: 1000kg+ is an ordinary total — the "are you a truck?" prompt
    // must not fire here the way it does on a single lift.
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillTotal('1100')

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeEnabled()
  })

  it('offers the world record instead of asking if you are a truck', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillTotal('1200')

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent(/new world record/i)
    expect(alert).not.toHaveTextContent(/are you a truck\?/i)
    expect(screen.getByRole('button', { name: /get my rank/i })).toBeDisabled()
  })

  it('still asks if you are a truck for a single lift at the same weight', () => {
    render(<LiftForm username="tester" onResult={vi.fn()} />)
    fillForm({ exercise: 'deadlift', weight: '1200' })

    expect(screen.getByRole('alert')).toHaveTextContent(/are you a truck\?/i)
  })
})
