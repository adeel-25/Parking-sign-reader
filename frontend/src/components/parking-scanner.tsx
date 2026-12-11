import { useEffect, useRef, useState } from 'react';
import { saveScan } from '@/storage/scan-history';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { API_BASE_URL } from '@/config/api';
import {
  ActivityIndicator,
  Alert,
  Image,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { File as ExpoFile } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';
import * as ImageManipulator from 'expo-image-manipulator';
import * as Speech from 'expo-speech';
import { Feather } from '@expo/vector-icons';
import { fetch as expoFetch } from 'expo/fetch';
import Markdown from 'react-native-markdown-display';
import { translations, type LanguageCode } from '@/i18n/translations';

// Photos are shrunk to this size before upload (faster upload and scan).
const MAX_PHOTO_SIDE = 2000;

// Give up after this long (the cloud server may need time to start up).
const REQUEST_TIMEOUT_MS = 180000;
import {
  getCachedCampusDirectory,
  loadCachedCampusDirectory,
  refreshCampusDirectory,
} from '@/storage/campus-directory';

type ParkingScannerProps = {
  onBack: () => void;
  mode?: 'parking' | 'campus';
};

type CampusDirectoryResult = {
  department: string;
  room: string;
  building: string;
};

type AnalysisResult = {
  success: boolean;
  message?: string;
  ocr_text: string;
  explanation: string;
  sign_count: number;
  warning?: string;
};

export default function ParkingScanner({
  onBack,
  mode = 'parking',
}: ParkingScannerProps) {
  const [photo, setPhoto] = useState<string | null>(null);
  const [previewPhoto, setPreviewPhoto] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [language, setLanguage] = useState<LanguageCode>('en');
  const t = translations[language];
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<CampusDirectoryResult[]>(
    () => mode === 'campus' ? getCachedCampusDirectory() ?? [] : []
  );
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);
  const searchRequestId = useRef(0);

  useEffect(() => {
    async function loadLanguage() {
      try {
        const saved = await AsyncStorage.getItem('@parkscan/preferred-language');
        setLanguage(saved === 'es' ? 'es' : 'en');
      } catch (err) {
        console.error('Unable to load language preference:', err);
      }
    }

    loadLanguage();
  }, []);

  // Stop speech when the analysis changes or the scanner closes.
  useEffect(() => {
    setIsSpeaking(false);

    return () => {
      if (mode === 'parking') {
        void Speech.stop().catch((err) => {
          console.error('Speech cleanup error:', err);
        });
      }
    };
  }, [analysis, mode]);

  // Stop the current speech and reset playback state.
  async function stopSpeaking() {
    try {
      await Speech.stop();
    } catch (err) {
      console.error('Unable to stop speech:', err);
    } finally {
      setIsSpeaking(false);
    }
  }

  // Read the parking sign AI explanation aloud.
  function speakExplanation() {
    if (mode !== 'parking' || !analysis?.explanation?.trim()) {
      return;
    }

    if (isSpeaking) {
      void stopSpeaking();
      return;
    }

    // Remove common Markdown formatting before reading.
    const speechText = analysis.explanation
      .replace(/[*#`_]/g, '')
      .trim();

    if (!speechText) return;

    setIsSpeaking(true);

    try {
      Speech.speak(speechText, {
        language: language === 'es' ? 'es-ES' : 'en-US',
        pitch: 1.0,
        rate: 0.9,
        onDone: () => setIsSpeaking(false),
        onStopped: () => setIsSpeaking(false),
        onError: (err) => {
          console.error('Speech playback error:', err);
          setIsSpeaking(false);
        },
      });
    } catch (err) {
      console.error('Unable to start speech:', err);
      setIsSpeaking(false);
    }
  }

  async function searchCampusDirectory() {
    const query = searchQuery.trim().toLowerCase();
    const requestId = ++searchRequestId.current;

    setSearchError(null);
    setHasSearched(true);

    try {
      let entries = getCachedCampusDirectory();

      if (entries === null) {
        setSearchLoading(true);
        entries = await loadCachedCampusDirectory();
      }

      if (entries === null) {
        entries = await refreshCampusDirectory(API_BASE_URL);
      }

      if (requestId !== searchRequestId.current) return;

      const results = entries
        .filter(
          (entry) =>
            entry.department.toLowerCase().includes(query) ||
            entry.room.toLowerCase().includes(query) ||
            entry.building.toLowerCase().includes(query)
        )
        .sort((a, b) => {
          const getRank = (entry: (typeof entries)[number]) => {
            const department = entry.department.toLowerCase();
            const room = entry.room.toLowerCase();
            const building = entry.building.toLowerCase();

            if (!query) return 0;
            if (department === query || room === query || building === query) return 0;
            if (department.startsWith(query)) return 1;
            if (department.includes(query)) return 2;
            if (room.startsWith(query) || building.startsWith(query)) return 3;
            return 4;
          };

          return (
            getRank(a) - getRank(b) ||
            a.department.localeCompare(b.department)
          );
        });

      setSearchResults(results);
    } catch (err) {
      if (requestId !== searchRequestId.current) return;

      console.error('Campus directory search error:', err);

      setSearchError(
        language === 'es'
          ? 'No se pudo realizar la búsqueda. Inténtalo de nuevo.'
          : 'Unable to search the campus directory. Please try again.'
      );
    } finally {
      if (requestId === searchRequestId.current) {
        setSearchLoading(false);
      }
    }
  }

  useEffect(() => {
    if (mode !== 'campus') return;

    void searchCampusDirectory();

    return () => {
      searchRequestId.current += 1;
    };
  }, [searchQuery, mode, language]);

  async function selectPhoto(uri: string, width?: number, height?: number) {
    try {
      // Shrink large photos so the longest side is at most MAX_PHOTO_SIDE.
      const resize: ImageManipulator.Action[] = [];
      if (width && height && Math.max(width, height) > MAX_PHOTO_SIDE) {
        resize.push({
          resize: width >= height
            ? { width: MAX_PHOTO_SIDE }
            : { height: MAX_PHOTO_SIDE },
        });
      }

      // Convert camera/gallery images to JPEG.
      const convertedImage =
        await ImageManipulator.manipulateAsync(
          uri,
          resize,
          {
            compress: 0.9,
            format: ImageManipulator.SaveFormat.JPEG,
          }
        );

      console.log('Original photo:', uri);
      console.log('Converted JPEG:', convertedImage.uri);

      setPhoto(convertedImage.uri);
      setAnalysis(null);
      setError(null);
    } catch (err) {
      console.log('Image conversion error:', err);

      Alert.alert(
        t.imageError,
        t.imageConvertError
      );
    }
  }

  async function takePhoto() {
    try {
      const permission =
        await ImagePicker.requestCameraPermissionsAsync();

      if (!permission.granted) {
        Alert.alert(
          t.cameraPermission,
          t.cameraPermissionMessage
        );
        return;
      }

      const result = await ImagePicker.launchCameraAsync({
        mediaTypes: ['images'],
        quality: 1,
      });

      if (!result.canceled && result.assets.length > 0) {
        const asset = result.assets[0];
        await selectPhoto(asset.uri, asset.width, asset.height);
      }
    } catch (err) {
      console.log('Camera error:', err);

      Alert.alert(
        t.cameraError,
        t.cameraOpenError
      );
    }
  }

  async function uploadPhoto() {
    try {
      const result =
        await ImagePicker.launchImageLibraryAsync({
          mediaTypes: ['images'],
          allowsMultipleSelection: false,
          quality: 1,
        });

      if (!result.canceled && result.assets.length > 0) {
        const asset = result.assets[0];

        console.log('Selected image:', asset.fileName);
        console.log('Original MIME:', asset.mimeType);

        await selectPhoto(asset.uri, asset.width, asset.height);
      }
    } catch (err) {
      console.log('Gallery error:', err);

      Alert.alert(
        t.galleryError,
        t.galleryOpenError
      );
    }
  }

  function removePhoto() {
    if (loading) return;

    setPhoto(null);
    setAnalysis(null);
    setError(null);
  }

  async function analyzePhoto() {
    if (!photo || loading) return;

    setLoading(true);
    setError(null);
    setAnalysis(null);

    try {
      const formData = new FormData();

      if (Platform.OS === 'web') {
        // On web, the photo is a browser URL, so read it as a Blob.
        const imageBlob = await (await fetch(photo)).blob();

        if (imageBlob.size === 0) {
          throw new Error(t.missingImage);
        }

        formData.append('file', imageBlob, 'photo.jpg');
      } else {
        const imageFile = new ExpoFile(photo);

        console.log('----- IMAGE UPLOAD DEBUG -----');
        console.log('Photo URI:', photo);
        console.log('File name:', imageFile.name);
        console.log('File type:', imageFile.type);
        console.log('File size:', imageFile.size);
        console.log('File exists:', imageFile.exists);
        console.log('API URL:', `${API_BASE_URL}${mode === 'campus' ? '/analyze-campus' : '/analyze'}`);
        console.log('------------------------------');

        if (!imageFile.exists || imageFile.size === 0) {
          throw new Error(
            t.missingImage
          );
        }

        formData.append('file', imageFile);
      }

      // Read the user's saved language preference.
      const savedLanguage = await AsyncStorage.getItem('@parkscan/preferred-language');
      const language = savedLanguage === 'es' ? 'es' : 'en';

      // Send the language to the FastAPI backend.
      formData.append('language', language);
      const now = new Date();
      const datePart = now.toLocaleDateString('en-US', {
        weekday: 'long',
        year: 'numeric',
        month: 'long',
        day: 'numeric',
      });
      const timePart = now.toLocaleTimeString('en-US', {
        hour: 'numeric',
        minute: '2-digit',
      });
      const time24 = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
      const currentTime = `${datePart}, ${timePart} (${time24} in 24-hour time)`;
      formData.append('current_time', currentTime);
      console.log('Current time sent:', currentTime);

      console.log('Selected analysis language:', language);

      console.log('Uploading JPEG to FastAPI...');

      // Expo fetch supports ExpoFile uploads.
      const endpoint =
        mode === 'campus' ? '/analyze-campus' : '/analyze';

      const url = `${API_BASE_URL}${endpoint}`;

      // Stop waiting after REQUEST_TIMEOUT_MS.
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

      let response;
      try {
        // Browsers use the standard fetch; the phone app uses Expo fetch.
        response =
          Platform.OS === 'web'
            ? await fetch(url, { method: 'POST', body: formData, signal: controller.signal })
            : await expoFetch(url, { method: 'POST', body: formData, signal: controller.signal });
      } catch (networkError) {
        console.log('Network error:', networkError);
        throw new Error(controller.signal.aborted ? t.timeoutError : t.connectionError);
      } finally {
        clearTimeout(timeout);
      }

      console.log('Server status:', response.status);

      // The server normally answers in JSON; anything else is treated as a server error.
      let result: AnalysisResult & {
        detail?: string;
      };
      try {
        result = await response.json();
      } catch {
        throw new Error(t.serverError);
      }

      if (!response.ok) {
        throw new Error(
          result.detail || t.serverError
        );
      }

      if (!result.success) {
        setError(
          result.message || t.noSigns
        );
        return;
      }

      console.log('Analysis successful!');
      console.log('Detected signs:', result.sign_count);

      setAnalysis(result);

      try {
        await saveScan({
          mode,
          signCount: result.sign_count,
          ocrText: result.ocr_text,
          explanation: result.explanation,
          warning: result.warning,
        });

        console.log('Scan saved to history successfully.');
      } catch (historyError) {
        console.log('Unable to save scan history:', historyError);

        Alert.alert(
          t.historyNotSaved,
          t.historySaveError
        );
      }
    } catch (err) {
      console.log('Analysis error:', err);

      setError(
        err instanceof Error
          ? err.message
          : t.connectionError
      );
    } finally {
      setLoading(false);
    }
  }

  function handleBack() {
    if (loading) {
      Alert.alert(
        t.analysisInProgress,
        t.waitForAnalysis
      );
      return;
    }

    if (!photo) {
      onBack();
      return;
    }

    Alert.alert(
      t.leaveScanner,
      t.leaveWarning,
      [
        {
          text: t.cancel,
          style: 'cancel',
        },
        {
          text: t.leave,
          style: 'destructive',
          onPress: onBack,
        },
      ]
    );
  }

  // Use a fixed layout for the campus directory and scrolling for parking.
  const ScreenContainer = mode === 'campus' ? View : ScrollView;

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" />

      <ScreenContainer
        {...(mode === 'campus'
          ? { style: styles.campusContent }
          : {
            contentContainerStyle: styles.content,
            showsVerticalScrollIndicator: false,
          })}
      >

        <Pressable
          onPress={handleBack}
          style={[
            styles.backButton,
            mode === 'campus' && styles.campusBackButton,
          ]}
        >
          <Text style={styles.backText}>
            ← {t.backToHome}
          </Text>
        </Pressable>

        <Text style={styles.label}>PARKSCAN</Text>

        <Text
          style={[
            styles.title,
            mode === 'campus' && styles.campusTitle,
          ]}
        >
          {mode === 'campus'
            ? language === 'es'
              ? 'Directorio del campus'
              : 'Campus Directory'
            : t.parkingScanner}
        </Text>

        <Text
          style={[
            styles.subtitle,
            mode === 'campus' && styles.campusSubtitle,
          ]}
        >
          {mode === 'campus'
            ? language === 'es'
              ? 'Encuentra departamentos de Brooklyn College por nombre, número de sala o edificio.'
              : 'Find Brooklyn College departments by name, room number, or building.'
            : t.parkingSubtitle}
        </Text>

        {mode === 'campus' && (
          <View
            style={[
              styles.directoryCard,
              styles.campusDirectoryCard,
              { marginTop: 12 },
            ]}
          >
            <TextInput
              style={styles.directoryInput}
              placeholder={
                language === 'es'
                  ? 'Buscar en el campus...'
                  : 'Search campus directory...'
              }
              placeholderTextColor="#94A3B8"
              value={searchQuery}
              onChangeText={(value) => {
                searchRequestId.current += 1;
                setSearchQuery(value);
                setSearchResults([]);
                setSearchError(null);
                setHasSearched(false);
                setSearchLoading(false);
              }}
              returnKeyType="search"
              onSubmitEditing={searchCampusDirectory}
              autoCorrect={false}
            />

            {searchLoading && (
              <ActivityIndicator size="small" color="#40D8FF" />
            )}

            {searchError && (
              <Text style={styles.directoryError}>
                {searchError}
              </Text>
            )}

            {hasSearched &&
              !searchLoading &&
              !searchError &&
              searchResults.length === 0 && (
                <Text style={styles.subtitle}>
                  {language === 'es'
                    ? 'No se encontraron resultados.'
                    : 'No matching results found.'}
                </Text>
              )}

            <ScrollView
              style={styles.campusResultsScroll}
              contentContainerStyle={styles.campusResultsContent}
              showsVerticalScrollIndicator={true}
              keyboardShouldPersistTaps="never"
              keyboardDismissMode="on-drag"
            >

              {searchResults.map((item, index) => (
                <View
                  key={`${item.department}-${item.room}-${item.building}-${index}`}
                  style={styles.directoryResult}
                >
                  <Text style={styles.directoryDepartment}>
                    {item.department}
                  </Text>

                  <Text style={styles.directoryDetail}>
                    {language === 'es' ? 'Sala: ' : 'Room: '}
                    {item.room}
                  </Text>

                  <Text style={styles.directoryDetail}>
                    {language === 'es' ? 'Edificio: ' : 'Building: '}
                    {item.building}
                  </Text>
                </View>
              ))}
            </ScrollView>
          </View>
        )}

        {mode === 'parking' && (
          <>
            {!photo ? (
              <View style={styles.emptyCard}>
                <Text style={styles.cameraIcon}>📷</Text>

                <Text style={styles.emptyTitle}>
                  {t.readyToScan}
                </Text>

                <Text style={styles.subtitle}>
                  {t.photoPrompt}
                </Text>
              </View>
            ) : (
              <View style={styles.reviewSection}>
                <Text style={styles.sectionTitle}>
                  {t.imageReview}
                </Text>

                <View style={styles.photoCard}>
                  <Pressable
                    onPress={() => setPreviewPhoto(photo)}
                  >
                    <Image
                      source={{ uri: photo }}
                      style={styles.photo}
                      resizeMode="contain"
                    />

                    <Text style={styles.previewHint}>
                      {t.tapToEnlarge}
                    </Text>
                  </Pressable>

                  {!loading && (
                    <Pressable
                      style={styles.removeButton}
                      onPress={removePhoto}
                    >
                      <Text style={styles.removeText}>
                        ✕ {t.removePhoto}
                      </Text>
                    </Pressable>
                  )}
                </View>
              </View>
            )}

            {!photo && (
              <>
                <Pressable
                  style={styles.primaryButton}
                  onPress={takePhoto}
                >
                  <Text style={styles.primaryButtonText}>
                    📷 {t.takePhoto}
                  </Text>
                </Pressable>

                <Pressable
                  style={styles.secondaryButton}
                  onPress={uploadPhoto}
                >
                  <Text style={styles.secondaryButtonText}>
                    🖼️ {t.uploadGallery}
                  </Text>
                </Pressable>
              </>
            )}

            {photo && !loading && (
              <Pressable
                style={styles.analyzeButton}
                onPress={analyzePhoto}
              >
                <Text style={styles.primaryButtonText}>
                  {analysis
                    ? `${t.analyzeAgain} ↻`
                    : `${t.analyzeParking} →`}
                </Text>
              </Pressable>
            )}

            {loading && (
              <View style={styles.loadingCard}>
                <ActivityIndicator
                  size="large"
                  color="#40D8FF"
                />

                <Text style={styles.loadingTitle}>
                  {t.analyzingParking}
                </Text>

                <Text style={styles.subtitle}>
                  {t.readingParking}
                </Text>
              </View>
            )}

            {error && (
              <View style={styles.errorCard}>
                <Text style={styles.errorTitle}>
                  {t.analysisFailed}
                </Text>

                <Text style={styles.errorText}>
                  {error}
                </Text>

                <Text style={styles.errorHint}>
                  {t.errorHint}
                </Text>
              </View>
            )}

            {analysis && (
              <View style={styles.resultsSection}>
                <Text style={styles.sectionTitle}>
                  {t.analysisResults}
                </Text>

                <View style={styles.resultCard}>
                  <Text style={styles.resultLabel}>
                    {t.detectedSigns}
                  </Text>

                  <Text style={styles.signCount}>
                    {analysis.sign_count}
                  </Text>
                </View>

                <View style={styles.resultCard}>
                  <Text style={styles.resultLabel}>
                    {t.aiExplanation}
                  </Text>

                  {mode === 'parking' && !!analysis.explanation?.trim() && (
                    <Pressable
                      style={[
                        styles.speechButton,
                        isSpeaking && styles.speechButtonActive,
                      ]}
                      onPress={speakExplanation}
                      accessibilityRole="button"
                      accessibilityLabel={
                        isSpeaking ? t.stopListening : t.listenExplanation
                      }
                    >
                      <Feather
                        name={isSpeaking ? 'square' : 'volume-2'}
                        size={20}
                        color={isSpeaking ? '#FF8F8F' : '#40D8FF'}
                      />

                      <Text
                        style={[
                          styles.speechButtonText,
                          isSpeaking && styles.speechButtonTextActive,
                        ]}
                      >
                        {isSpeaking ? t.stopListening : t.listenExplanation}
                      </Text>
                    </Pressable>
                  )}

                  <Markdown
                    style={{
                      body: {
                        color: '#FFFFFF',
                        fontSize: 16,
                        lineHeight: 26,
                      },
                      heading1: {
                        color: '#FFFFFF',
                        fontSize: 22,
                        fontWeight: 'bold',
                      },
                      heading2: {
                        color: '#FFFFFF',
                        fontSize: 19,
                        fontWeight: 'bold',
                      },
                      strong: {
                        fontWeight: 'bold',
                      },
                      bullet_list: {
                        marginVertical: 6,
                      },
                      paragraph: {
                        marginVertical: 8,
                      },
                    }}
                  >
                    {analysis.explanation || t.noExplanation}
                  </Markdown>
                </View>

                <View style={styles.resultCard}>
                  <Text style={styles.resultLabel}>
                    {t.extractedText}
                  </Text>

                  <Text style={styles.ocrText}>
                    {analysis.ocr_text}
                  </Text>
                </View>

                <View style={styles.warningCard}>
                  <Text style={styles.warningText}>
                    ⚠️{' '}
                    {language === 'es'
                      ? 'Las explicaciones de IA son solo orientativas. Verifica siempre las señales físicas de estacionamiento.'
                      : analysis.warning || t.checkPhysicalSigns}
                  </Text>

                  <Text style={styles.warningText}>
                    {t.arrowWarning}
                  </Text>
                </View>
              </View>
            )}
          </>
        )}
      </ScreenContainer>

      <Modal
        visible={mode === 'parking' && previewPhoto !== null}
        transparent
        animationType="fade"
        onRequestClose={() => setPreviewPhoto(null)}
      >
        <View style={styles.modalContainer}>
          {previewPhoto && (
            <Image
              source={{ uri: previewPhoto }}
              style={styles.fullImage}
              resizeMode="contain"
            />
          )}

          <Pressable
            style={styles.closeButton}
            onPress={() => setPreviewPhoto(null)}
          >
            <Text style={styles.primaryButtonText}>
              {t.close} ✕
            </Text>
          </Pressable>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({

  campusContent: {
    flex: 1,
    paddingHorizontal: 20,
    paddingTop: 10,
    paddingBottom: 12,
  },

  campusBackButton: {
    marginBottom: 10,
  },

  campusTitle: {
    marginTop: 6,
    fontSize: 26,
  },

  campusSubtitle: {
    marginTop: 6,
    lineHeight: 20,
  },

  campusDirectoryCard: {
    flex: 1,
    padding: 12,
    marginBottom: 0,
    gap: 8,
  },

  campusResultsScroll: {
    flex: 1,
  },

  campusResultsContent: {
    gap: 8,
    paddingBottom: 16,
  },

  directoryCard: {
    backgroundColor: '#151F30',
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#334155',
    padding: 16,
    marginBottom: 20,
    gap: 12,
  },

  directoryInput: {
    backgroundColor: '#0B1120',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 14,
    color: '#FFFFFF',
    fontSize: 16,
  },

  directoryResult: {
    backgroundColor: '#0B1120',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 12,
    padding: 14,
    gap: 6,
  },

  directoryDepartment: {
    color: '#40D8FF',
    fontSize: 16,
    fontWeight: '700',
  },

  directoryDetail: {
    color: '#E2E8F0',
    fontSize: 14,
    lineHeight: 21,
  },

  directoryError: {
    color: '#F87171',
    fontSize: 14,
    lineHeight: 21,
  },

  container: {
    flex: 1,
    backgroundColor: '#07182B',
  },

  content: {
    paddingHorizontal: 20,
    paddingTop: 20,
    paddingBottom: 110,
  },

  backButton: {
    paddingVertical: 12,
    marginBottom: 20,
  },

  backText: {
    color: '#40D8FF',
    fontSize: 16,
    fontWeight: '600',
  },

  label: {
    color: '#40D8FF',
    fontSize: 12,
    fontWeight: 'bold',
    letterSpacing: 2,
  },

  title: {
    color: '#FFFFFF',
    fontSize: 29,
    fontWeight: 'bold',
    marginTop: 10,
  },

  subtitle: {
    color: '#AFC2D6',
    fontSize: 14,
    lineHeight: 22,
    marginTop: 10,
  },

  emptyCard: {
    backgroundColor: '#102C46',
    borderRadius: 20,
    borderWidth: 1,
    borderColor: '#286087',
    alignItems: 'center',
    padding: 32,
    marginVertical: 28,
  },

  cameraIcon: {
    fontSize: 50,
    marginBottom: 15,
  },

  emptyTitle: {
    color: '#FFFFFF',
    fontSize: 20,
    fontWeight: 'bold',
  },

  reviewSection: {
    marginVertical: 25,
  },

  sectionTitle: {
    color: '#FFFFFF',
    fontSize: 20,
    fontWeight: 'bold',
    marginBottom: 15,
  },

  photoCard: {
    backgroundColor: '#102C46',
    borderRadius: 16,
    padding: 12,
    marginBottom: 15,
    borderWidth: 1,
    borderColor: '#204662',
  },

  photo: {
    width: '100%',
    height: 230,
  },

  previewHint: {
    color: '#AFC2D6',
    fontSize: 12,
    textAlign: 'center',
    marginTop: 6,
  },

  removeButton: {
    alignItems: 'center',
    paddingVertical: 14,
    marginTop: 8,
  },

  removeText: {
    color: '#FF9999',
    fontSize: 14,
    fontWeight: '600',
  },

  primaryButton: {
    backgroundColor: '#087CA3',
    borderRadius: 14,
    padding: 17,
    alignItems: 'center',
    marginBottom: 12,
  },

  primaryButtonText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: 'bold',
  },

  secondaryButton: {
    borderColor: '#40D8FF',
    borderWidth: 1,
    borderRadius: 14,
    padding: 17,
    alignItems: 'center',
    marginBottom: 12,
  },

  secondaryButtonText: {
    color: '#40D8FF',
    fontSize: 16,
    fontWeight: 'bold',
  },

  analyzeButton: {
    backgroundColor: '#086A80',
    borderRadius: 14,
    padding: 18,
    alignItems: 'center',
    marginTop: 12,
  },

  loadingCard: {
    backgroundColor: '#102C46',
    borderRadius: 16,
    padding: 25,
    alignItems: 'center',
    marginTop: 20,
  },

  loadingTitle: {
    color: '#FFFFFF',
    fontSize: 18,
    fontWeight: 'bold',
    marginTop: 15,
  },

  errorCard: {
    backgroundColor: '#3B2028',
    borderColor: '#B85463',
    borderWidth: 1,
    borderRadius: 16,
    padding: 18,
    marginTop: 20,
  },

  errorTitle: {
    color: '#FF9999',
    fontSize: 17,
    fontWeight: 'bold',
    marginBottom: 8,
  },

  errorText: {
    color: '#FFFFFF',
    fontSize: 14,
    lineHeight: 21,
  },

  errorHint: {
    color: '#D6B7C0',
    fontSize: 12,
    lineHeight: 19,
    marginTop: 10,
  },

  resultsSection: {
    marginTop: 30,
  },

  resultCard: {
    backgroundColor: '#102C46',
    borderRadius: 16,
    padding: 18,
    marginTop: 12,
    borderWidth: 1,
    borderColor: '#204662',
  },

  resultLabel: {
    color: '#40D8FF',
    fontSize: 12,
    fontWeight: 'bold',
    letterSpacing: 1.2,
    marginBottom: 12,
  },

  speechButton: {
    backgroundColor: '#153B55',
    borderWidth: 1,
    borderColor: '#40D8FF',
    borderRadius: 12,
    paddingVertical: 12,
    paddingHorizontal: 16,
    minHeight: 48,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    marginBottom: 16,
  },

  speechButtonActive: {
    backgroundColor: '#382B38',
    borderColor: '#FF8F8F',
  },

  speechButtonText: {
    color: '#40D8FF',
    fontSize: 15,
    fontWeight: '600',
    textAlign: 'center',
  },

  speechButtonTextActive: {
    color: '#FF8F8F',
  },

  signCount: {
    color: '#FFFFFF',
    fontSize: 30,
    fontWeight: 'bold',
  },

  resultText: {
    color: '#FFFFFF',
    fontSize: 15,
    lineHeight: 24,
  },

  ocrText: {
    color: '#AFC2D6',
    fontSize: 14,
    lineHeight: 22,
  },

  warningCard: {
    backgroundColor: '#2B2B25',
    borderRadius: 14,
    padding: 16,
    marginTop: 15,
  },

  warningText: {
    color: '#F0D89C',
    fontSize: 12,
    lineHeight: 19,
    marginBottom: 6,
  },

  modalContainer: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.96)',
    alignItems: 'center',
    justifyContent: 'center',
  },

  fullImage: {
    width: '95%',
    height: '75%',
  },

  closeButton: {
    backgroundColor: '#087CA3',
    borderRadius: 14,
    padding: 16,
    marginTop: 20,
  },
});
