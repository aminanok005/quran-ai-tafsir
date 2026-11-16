import re

with open('apps/web/next.config.js', 'r') as f:
    content = f.read()

rewrites_block = """  rewrites: async () => [
    {
      source: "/api/v1/:path*",
      destination: "http://127.0.0.1:8011/api/v1/:path*",
    },
  ],
  webpack: (config, { isServer }) => {"""

content = content.replace('  webpack: (config, { isServer }) => {', rewrites_block)

with open('apps/web/next.config.js', 'w') as f:
    f.write(content)
