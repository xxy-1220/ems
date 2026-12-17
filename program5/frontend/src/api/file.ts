import { upload } from './client'

export type UploadScene = 'item' | 'avatar' | 'evidence'

export interface UploadedImage {
  url: string
  width: number
  height: number
}

export const fileApi = {
  uploadImage: (file: File, scene: UploadScene = 'item') => {
    const form = new FormData()
    form.append('file', file)
    form.append('scene', scene)
    return upload<UploadedImage>('/files/images', form)
  },
}
