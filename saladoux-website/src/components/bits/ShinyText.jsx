/*
 * ShinyText, adapted from React Bits:
 * https://github.com/DavidHDev/react-bits/tree/main/src/content/TextAnimations/ShinyText
 * MIT + Commons Clause, (c) David Haz.
 *
 * Changes: the shine is a soft highlight sweeping over text in its own colour (background-clip),
 * slower and subtler, and switched off by CSS under prefers-reduced-motion.
 */
export default function ShinyText({ text, as: Tag = 'span', className = '', speed = 5 }) {
  return (
    <Tag className={`shiny-text ${className}`} style={{ '--shine-speed': `${speed}s` }}>
      {text}
    </Tag>
  )
}
