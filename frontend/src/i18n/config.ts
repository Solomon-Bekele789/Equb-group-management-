import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import baseAm from './locales/am.json'
import baseEn from './locales/en.json'
import { webLabelsAm, webLabelsEn } from './webLabels'

const savedLang =
  typeof window !== 'undefined' ? (window.localStorage.getItem('equb.lang') ?? 'en') : 'en'

void i18n.use(initReactI18next).init({
  resources: {
    en: { translation: { ...baseEn, ...webLabelsEn } },
    am: { translation: { ...baseAm, ...webLabelsAm } },
  },
  lng: savedLang === 'am' ? 'am' : 'en',
  fallbackLng: 'en',
  keySeparator: false,
  nsSeparator: false,
  interpolation: {
    escapeValue: false,
  },
})

export default i18n
