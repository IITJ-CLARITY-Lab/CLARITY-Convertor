import React from 'react';
import { render, screen } from '@testing-library/react';

jest.mock('react-router-dom', () => {
  const React = require('react');
  const location = { pathname: '/login' };

  return {
    BrowserRouter: ({ children }) => <>{children}</>,
    Routes: ({ children }) => {
      const routes = React.Children.toArray(children);
      const match = routes.find((child) => child.props.path === location.pathname);
      if (match) {
        return match.props.element;
      }
      const fallback = routes.find((child) => child.props.path === '/');
      return fallback ? fallback.props.element : null;
    },
    Route: ({ element }) => element,
    Navigate: ({ to }) => <div data-testid="navigate" data-to={to} />,
    useNavigate: () => () => {},
    useLocation: () => location,
    Link: ({ to, children, ...rest }) => (
      <a href={to} {...rest}>
        {children}
      </a>
    ),
  };
});

import App from './App';

test('renders login heading', () => {
  render(<App />);
  const heading = screen.getByRole('heading', { name: /login/i });
  expect(heading).toBeInTheDocument();
});
