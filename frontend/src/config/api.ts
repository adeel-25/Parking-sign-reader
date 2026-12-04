// Centralized backend API configuration for ParkScan.
// This allows all components to use the same backend URL
// without hardcoding the address in multiple files.

// Set EXPO_PUBLIC_API_BASE_URL in frontend/.env.local
// to your computer's local IP address when testing on a physical device.
// If no environment variable is provided, localhost is used by default.

export const API_BASE_URL =
  process.env.EXPO_PUBLIC_API_BASE_URL || 'http://localhost:8000';