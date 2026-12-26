/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        kinly: {
          pine: "#135D54",
          pineDeep: "#0D423C",
          pineSoft: "#E8F2F0",
          coral: "#E25B45",
          coralSoft: "#FDF0ED",
          porcelain: "#F7F9F8",
          border: "#DCE4E1",
          ink: "#162321",
          slate: "#526461",
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', '"Cairo"', "system-ui", "sans-serif"],
        arabic: ['"Cairo"', '"Plus Jakarta Sans"', "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
