// Extends app.json. EXPO_BASE_PATH serves the web build under a sub-path, e.g. "/nutrifast" for
// GitHub Pages (https://<user>.github.io/nutrifast/). Empty in development.
module.exports = ({ config }) => ({
  ...config,
  experiments: {
    ...config.experiments,
    ...(process.env.EXPO_BASE_PATH ? { baseUrl: process.env.EXPO_BASE_PATH } : {}),
  },
});
