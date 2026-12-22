import { Component } from 'react'
import { report } from '../report.js'

/** Shows `fallback` when something inside it crashes, instead of a blank page. */
export default class Guard extends Component {
  state = { broken: false }

  static getDerivedStateFromError() {
    return { broken: true }
  }

  componentDidCatch(error) {
    report(error)
  }

  render() {
    return this.state.broken ? this.props.fallback : this.props.children
  }
}
