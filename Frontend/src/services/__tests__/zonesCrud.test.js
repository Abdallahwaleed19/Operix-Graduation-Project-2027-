import test from 'node:test';
import assert from 'node:assert/strict';

import apiClient from '../apiClient.js';
import {
  ZONE_CANVAS_HEIGHT,
  ZONE_CANVAS_WIDTH,
  canvasPointsToNormalized,
  mapBackendZone,
  normalizedToCanvasPoints,
  zoneService,
} from '../zoneService.js';

test('canvasPointsToNormalized and normalizedToCanvasPoints roundtrip safely and clamp bounds', () => {
  const pts = [
    { x: 120, y: 100 },
    { x: 600, y: 400 },
    { x: -20, y: 500 },
  ];
  const norm = canvasPointsToNormalized(pts, ZONE_CANVAS_WIDTH, ZONE_CANVAS_HEIGHT);
  assert.deepEqual(norm, [
    { x: 0.2, y: 0.25 },
    { x: 1, y: 1 },
    { x: 0, y: 1 },
  ]);

  const back = normalizedToCanvasPoints(norm, ZONE_CANVAS_WIDTH, ZONE_CANVAS_HEIGHT);
  assert.deepEqual(back, [
    { x: 120, y: 100 },
    { x: 600, y: 400 },
    { x: 0, y: 400 },
  ]);
});

test('zoneService CRUD methods call /zones REST endpoints and normalize responses', async () => {
  const calls = [];
  const origGet = apiClient.get;
  const origPost = apiClient.post;
  const origPatch = apiClient.patch;
  const origDelete = apiClient.delete;

  const sampleZone = {
    id: 'z-1',
    factory_id: 'f-1',
    camera_id: 'cam-1',
    camera_name: 'Press Cam 01',
    name: 'Press Danger Zone',
    zone_type: 'restricted',
    polygon: [
      { x: 0.1, y: 0.1 },
      { x: 0.5, y: 0.1 },
      { x: 0.5, y: 0.5 },
    ],
    version: 1,
    is_active: true,
  };

  try {
    apiClient.get = async (path) => {
      calls.push(['GET', path]);
      return { items: [sampleZone], total: 1 };
    };
    apiClient.post = async (path, body) => {
      calls.push(['POST', path, body]);
      return sampleZone;
    };
    apiClient.patch = async (path, body) => {
      calls.push(['PATCH', path, body]);
      return { ...sampleZone, ...body, version: 2 };
    };
    apiClient.delete = async (path) => {
      calls.push(['DELETE', path]);
      return { deleted: true, id: 'z-1' };
    };

    const list = await zoneService.getZones({ camera_id: 'cam-1', zone_type: 'restricted' });
    assert.equal(list.length, 1);
    assert.equal(list[0].camera_name, 'Press Cam 01');
    assert.equal(calls[0][1], '/zones?camera_id=cam-1&zone_type=restricted');

    const created = await zoneService.createZone({
      name: '  Press Danger Zone  ',
      camera_id: 'cam-1',
      zone_type: 'restricted',
      polygon: sampleZone.polygon,
    });
    assert.equal(created.id, 'z-1');
    assert.equal(calls[1][0], 'POST');
    assert.equal(calls[1][2].name, 'Press Danger Zone');

    const updated = await zoneService.updateZone('z-1', { name: 'Updated Zone', is_active: false });
    assert.equal(updated.version, 2);
    assert.equal(updated.is_active, false);
    assert.equal(calls[2][1], '/zones/z-1');

    const deleted = await zoneService.deleteZone('z-1');
    assert.equal(deleted.deleted, true);
    assert.equal(calls[3][1], '/zones/z-1');
  } finally {
    apiClient.get = origGet;
    apiClient.post = origPost;
    apiClient.patch = origPatch;
    apiClient.delete = origDelete;
  }
});

test('mapBackendZone handles null and partial fields gracefully', () => {
  assert.equal(mapBackendZone(null), null);
  const mapped = mapBackendZone({ id: 'z-2', camera_id: 'c-2' });
  assert.equal(mapped.name, 'Unnamed Zone');
  assert.equal(mapped.zone_type, 'restricted');
  assert.equal(mapped.is_active, true);
  assert.deepEqual(mapped.polygon, []);
});
