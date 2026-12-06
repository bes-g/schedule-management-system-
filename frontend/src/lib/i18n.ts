export type AppLocale = 'en' | 'am';

export const TRANSLATIONS = {
  en: {
    appName: 'ClassScheduler',
    department: 'Engineering department',
    menuGroup: 'Menu',
    generalGroup: 'General',
    nav: {
      dashboard: 'Dashboard',
      rooms: 'Rooms',
      freeRooms: 'Free rooms',
      courses: 'Courses',
      teachers: 'Teachers',
      sections: 'Sections',
      generate: 'Generate',
      schedules: 'Schedules',
      settings: 'Settings',
      help: 'Help',
      studentView: 'Student view',
      signOut: 'Sign out',
    },
    promo: {
      title: 'Print every sheet',
      subtitle: 'All sections, teachers and rooms, ready for A4.',
      cta: 'Download PDF',
    },
    topbar: {
      searchPlaceholder: 'Search courses, rooms, teachers',
      adminName: 'Admin',
      adminRole: 'Department scheduler',
    },
    dashboard: {
      title: 'Dashboard',
      subtitle: "Plan, check, and print this semester's timetables.",
      generateCta: 'Generate timetable',
      importExcelCta: 'Import Excel',
      sectionsCard: 'Sections scheduled',
      coursesCard: 'Courses',
      roomsCard: 'Rooms',
      teachersCard: 'Teachers',
      printA4: 'Print A4',
      roomUseByDay: 'Room use by day',
      nextStep: 'Next step',
      teacherLoad: 'Teacher load',
      addTeacher: 'Add teacher',
      roomHours: 'Room hours',
      generalRoomsUsed: 'General rooms used',
      classDay: 'Class day',
    },
    rooms: {
      title: 'Rooms',
      subtitle: 'Capacity and type decide where each class can go.',
      resetPreset: 'Reset to preset rooms',
      addRoom: 'Add room',
      addCustomType: 'Add custom room type',
      allFilter: 'All',
      colRoom: 'Room',
      colType: 'Type',
      colCapacity: 'Capacity',
      colStatus: 'Status',
      active: 'Active',
      inactive: 'Inactive',
      deleteAction: 'Delete',
    },
  },
} as const;

export function useStrings(locale: AppLocale = 'en') {
  return TRANSLATIONS[locale === 'am' ? 'en' : 'en'];
}
