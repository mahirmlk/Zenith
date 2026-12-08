/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './app/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        ink: {
          DEFAULT: '#171717',
          50: '#FAFAFA',
          100: '#F5F5F5',
          200: '#E5E5E5',
          300: '#D4D4D4',
          400: '#A3A3A3',
          500: '#737373',
          600: '#525252',
          700: '#404040',
          800: '#262626',
          900: '#171717',
          950: '#0A0A0A',
        },
        zenith: {
        bg: '#FFFFFF',
        surface: '#F5F5F5',
        border: '#E5E5E5',
        body: '#525252',
        muted: '#737373',
        'muted-light': '#A3A3A3',
        primary: '#171717',
        secondary: '#171717',
        accent: '#F5F5F5',
        'accent-soft': '#E5E5E5',
          'accent-glow': 'rgba(23, 23, 23, 0.08)',
        },
      },
      fontFamily: {
        sans: ['var(--font-geist)'],
        serif: ['var(--font-geist)'],
        mono: ['var(--font-geist-mono)'],
        jakarta: ['var(--font-plus-jakarta)'],
        space: ['var(--font-geist)'],
        outfit: ['var(--font-geist)'],
      },
      boxShadow: {
        'soft': '0 4px 20px -4px rgba(20, 20, 20, 0.08), 0 1px 3px -1px rgba(20, 20, 20, 0.04)',
        'soft-lg': '0 12px 40px -8px rgba(20, 20, 20, 0.10), 0 4px 12px -4px rgba(20, 20, 20, 0.06)',
        'card': '0 2px 12px -2px rgba(20, 20, 20, 0.06), 0 1px 2px -1px rgba(20, 20, 20, 0.02)',
        'card-hover': '0 4px 24px -4px rgba(20, 20, 20, 0.10), 0 2px 6px -2px rgba(20, 20, 20, 0.04)',
        'glow': '0 0 40px -12px rgba(64, 64, 64, 0.18)',
        'button': '0 4px 16px -4px rgba(20, 20, 20, 0.20)',
      },
      borderRadius: {
        'xl': '0.75rem',
        '2xl': '1rem',
        '3xl': '1.5rem',
      },
      transitionDuration: {
        '150': '150ms',
        '200': '200ms',
        '250': '250ms',
      },
      animation: {
        'float': 'float 6s ease-in-out infinite',
        'float-delayed': 'float 6s ease-in-out 2s infinite',
        'pulse-slow': 'pulse 4s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'fade-in': 'fadeIn 0.25s ease-out forwards',
        'slide-up': 'slideUp 0.25s ease-out forwards',
      },
      keyframes: {
        float: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-8px)' },
        },
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
    },
  },
  plugins: [],
};
