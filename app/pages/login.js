import { $, api } from './common.js';

api('/api/login').then(({ hint }) => { $('hint').textContent = hint; $('hint').hidden = !hint; }).catch(() => {});

$('form').onsubmit = async event => {
  event.preventDefault();
  const button = event.target.querySelector('button');
  button.disabled = true;
  try {
    await api('/api/login', { user: $('user').value, password: $('password').value });
    location.href = '/' + location.hash;
  } catch (problem) {
    $('problem').textContent = problem.message;
    $('problem').hidden = false;
    button.disabled = false;
  }
};
