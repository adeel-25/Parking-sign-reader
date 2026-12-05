import AsyncStorage from '@react-native-async-storage/async-storage';
import { fetch as expoFetch } from 'expo/fetch';

const CACHE_KEY = '@parkscan/campus-directory';

export type CampusDirectoryResult = {
  department: string;
  room: string;
  building: string;
};

let memoryCache: CampusDirectoryResult[] | null = null;
let pendingRequest: Promise<CampusDirectoryResult[]> | null = null;

function isValidDirectory(data: unknown): data is CampusDirectoryResult[] {
  return Array.isArray(data) && data.length > 0 &&
    data.every(
      (item) =>
        item &&
        typeof item.department === 'string' &&
        typeof item.room === 'string' &&
        typeof item.building === 'string'
    );
}

export function getCachedCampusDirectory() {
  return memoryCache;
}

export async function loadCachedCampusDirectory() {
  if (memoryCache !== null) {
    return memoryCache;
  }

  try {
    const saved = await AsyncStorage.getItem(CACHE_KEY);

    if (saved) {
      const data = JSON.parse(saved);

      if (isValidDirectory(data)) {
        memoryCache = data;
      }
    }
  } catch (error) {
    console.error('Unable to load campus directory cache:', error);
  }

  return memoryCache;
}

export async function refreshCampusDirectory(apiBaseUrl: string) {
  if (pendingRequest) {
    return pendingRequest;
  }

  pendingRequest = (async () => {
    const response = await expoFetch(
      `${apiBaseUrl}/campus-directory/search?query=`
    );

    if (!response.ok) {
      throw new Error('Unable to download campus directory.');
    }

    const data = await response.json();

    if (!data.success || !isValidDirectory(data.results)) {
      throw new Error('Invalid campus directory response.');
    }

    memoryCache = data.results;

    try {
      await AsyncStorage.setItem(
        CACHE_KEY,
        JSON.stringify(data.results)
      );
    } catch (error) {
      console.error('Unable to save campus directory cache:', error);
    }

    return data.results as CampusDirectoryResult[];
  })();

  try {
    return await pendingRequest;
  } finally {
    pendingRequest = null;
  }
}