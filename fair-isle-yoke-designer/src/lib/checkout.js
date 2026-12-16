/** Checks the order form. Messages say what to do, in the order the fields appear. */
export function checkOrder({ name, email, delivery, postcode }) {
  const errors = []
  const add = (field, text) => errors.push({ field, text })
  if (!name.trim()) add('name', 'Enter your name')
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) add('email', 'Enter an email address, like name@example.com')
  if (delivery === 'post' && !/^[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}$/i.test(postcode.trim())) add('postcode', 'Enter a UK postcode, like ZE1 0AA')
  return errors
}
