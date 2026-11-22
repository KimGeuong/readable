// API 호출에서 쓰는 에러 종류

/** 요청한 책이 없을 때 (백엔드 404, {"detail": "책을 찾을 수 없습니다"}) */
export class NotFoundError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'NotFoundError'
  }
}
