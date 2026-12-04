// 화면(컴포넌트)이 데이터를 받는 유일한 창구
// 화면은 항상 이 파일에서만 import 한다:  import { recommend } from '../api/index.ts'
//
// 가짜(mock)와 실제(real) 중 무엇을 쓸지는 frontend/.env 의 VITE_API_MODE 로 고른다.
//   VITE_API_MODE=real  → http.ts (axios로 실제 백엔드)
//   VITE_API_MODE=mock  → mock.ts (가짜 데이터, 시연 안전장치)
// 두 쪽 모두 함수 이름·모양이 같고, 실패하면 ApiError 를 던지므로 화면 코드는 그대로다.
import { API_BASE_URL, API_MODE } from '../config.ts'
import { createHttpApi } from './http.ts'
import * as mockApi from './mock.ts'

const api = API_MODE === 'mock' ? mockApi : createHttpApi(API_BASE_URL)

export const recommend = api.recommend
// 같은 취향으로 다른 책 보기 L11.1
export const recommendMore = api.recommendMore
export const getBook = api.getBook
export const getLibraries = api.getLibraries
// 대출 가능 여부 L10
export const getAvailability = api.getAvailability
// 로그인 L1
export const signup = api.signup
export const login = api.login
export const logout = api.logout
export const getMe = api.getMe
export const getBookshelf = api.getBookshelf
export const addToBookshelf = api.addToBookshelf
export const removeFromBookshelf = api.removeFromBookshelf
// 구글 로그인 L2
export const getGoogleEnabled = api.getGoogleEnabled
export const googleStartUrl = api.googleStartUrl
// (추가 질문 L3 의 clarify 는 L3.2 에서 지움: 문장만 검색해도 바로 결과)
// 회원정보 수정 · 탈퇴 L7
export const changeNickname = api.changeNickname
export const changePassword = api.changePassword
export const withdraw = api.withdraw
// 추천 반응 L11.2
export const getFeedback = api.getFeedback
export const putFeedback = api.putFeedback
export const deleteFeedback = api.deleteFeedback
// 저장한 취향 L11.4
export const getSavedPreferences = api.getSavedPreferences
export const putSavedPreferences = api.putSavedPreferences
export const deleteSavedPreferences = api.deleteSavedPreferences

export { ApiError, type ApiErrorKind } from './errors.ts'
