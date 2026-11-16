module.exports = {
  reactStrictMode: true,
  compiler: {
    removeConsole: process.env.NODE_ENV === "production",
  },
  eslint: {
    dirs: ["src"],
  },
  images: {
    domains: [
      "localhost",
      "api.quran.foundation",
      "cdn.quran.foundation"
    ],
  },
  experimental: {
    optimizeCss: true,
    optimizePackageImports: ["@headlessui/react", "lucide-react"],
  },
  i18n: {
    locales: ["th", "ar", "en"],
    defaultLocale: "th",
  },
  // เพิ่มส่วนนี้เพื่อเชื่อมต่อ API ไปยังพอร์ต 8011 ของ FastAPI
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: "http://127.0.0.1:8011/api/v1/:path*",
      },
    ];
  },
  trailingSlash: true,
  headers: async () => [
    {
      source: "/_next/static/:path*",
      headers: [
        {
          key: "Cache-Control",
          value: "public, max-age=31536000, immutable",
        },
      ],
    },
    {
      source: "/api/quran/:path*",
      headers: [
        {
          key: "Cache-Control",
          value: "public, max-age=3600, stale-while-revalidate=86400",
        },
      ],
    },
  ],
  rewrites: async () => [
    {
      source: "/api/v1/:path*",
      destination: "http://127.0.0.1:8011/api/v1/:path*",
    },
  ],
  webpack: (config, { isServer }) => {
    // Add custom webpack configuration if needed
    return config;
  },
  trailingSlash: true,
};